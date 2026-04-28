import os
import base64
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.utils import secure_filename
from pymongo import MongoClient
from bson.objectid import ObjectId  # Import for handling MongoDB ObjectIds

app = Flask(__name__)
app.secret_key = "secret_key"  # Needed for session management

# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")
db = client["digital_crop_selling"]
users_collection = db["users"]
crops_collection = db["crops"]
orders_collection = db["orders"]

@app.route('/')
def home():
    return render_template('index.html')

# Home Page for Farmers & Buyers
@app.route('/homes')
def homes():
    if 'user' in session:
        if session['user']['user_type'] == 'farmer':
            return redirect(url_for('home_page'))
        elif session['user']['user_type'] == 'buyer':  # ✅ Corrected line
            return redirect(url_for('buyers_dashboard'))
    return render_template('farmer/home_page.html')


# Register Page
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        phone = request.form['phone']
        email = request.form['email']
        password = request.form['password']
        user_type = request.form['user_type']  # 'farmer' or 'buyer'

        # Check if user already exists
        if users_collection.find_one({"email": email}):
            return "User already exists!"

        # Store user in MongoDB
        users_collection.insert_one({
            'name': name, 'phone': phone, 'email': email, 'password': password, 'user_type': user_type
        })
        return redirect(url_for('login'))

    return render_template('register.html')

# Login Page
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        user = users_collection.find_one({"email": email, "password": password})
        if user:
            session['user'] = {"name": user["name"], "email": user["email"], "user_type": user["user_type"]}
            return redirect(url_for('home_page' if user['user_type'] == 'farmer' else 'buyers_home'))  # Fixed reference

        return "Invalid credentials!"

    return render_template('login.html')

# Farmer Dashboard
@app.route('/home_page', methods=['GET', 'POST'])
def home_page():
    if 'user' not in session or session['user']['user_type'] != 'farmer':
        return redirect(url_for('login'))

    if request.method == 'POST':
        crop_name = request.form['crop_name']
        quantity = request.form['quantity']
        price = request.form['price']
        description = request.form['description']
        category = request.form['category']
        image = request.files['image']

        if image:
            image_data = base64.b64encode(image.read()).decode('utf-8')  # Convert image to base64
        else:
            image_data = None

        # Store crop in MongoDB
        crops_collection.insert_one({
            'farmer': session['user']['name'],
            'crop_name': crop_name,
            'quantity': quantity,
            'price': price,
            'description': description,
            'category': category,
            'image': image_data
        })

        return redirect(url_for('home_page'))

    crops = list(crops_collection.find())
    return render_template('farmer/home_page.html', crops=crops)

# Farmer's Crop Management
@app.route('/farmer_dashboard', methods=['GET'])
def farmer_dashboard():
    if 'user' not in session or session['user']['user_type'] != 'farmer':
        return redirect(url_for('login'))
    
    farmer_name = session['user']['name']
    crops = list(crops_collection.find({"farmer": farmer_name}))
    return render_template('farmer/farmer_dashboard.html', crops=crops)

@app.route('/edit_crop/<crop_id>', methods=['GET', 'POST'])
def edit_crop(crop_id):
    if 'user' not in session or session['user']['user_type'] != 'farmer':
        return redirect(url_for('login'))

    crop = crops_collection.find_one({"_id": ObjectId(crop_id)})

    if request.method == 'POST':
        crop_name = request.form['crop_name']
        quantity = request.form['quantity']
        price = request.form['price']
        description = request.form['description']
        category = request.form['category']

        # Update crop details
        crops_collection.update_one({"_id": ObjectId(crop_id)}, {"$set": {
            "crop_name": crop_name,
            "quantity": quantity,
            "price": price,
            "description": description,
            "category": category
        }})

        return redirect(url_for('farmer_dashboard'))

    return render_template('farmer/edit_crop.html', crop=crop)

@app.route('/delete_crop/<crop_id>', methods=['POST'])
def delete_crop(crop_id):
    if 'user' not in session or session['user']['user_type'] != 'farmer':
        return redirect(url_for('login'))

    crops_collection.delete_one({"_id": ObjectId(crop_id)})
    return redirect(url_for('farmer_dashboard'))

@app.route('/buyers_home', methods=['GET', 'POST'])
def buyers_home():
    if 'user' not in session or session['user'].get('user_type') != 'buyer':
        return redirect(url_for('login'))

    search_query = request.args.get('search', '').strip().lower()

    if request.method == 'POST':
        crop_id = request.form.get('crop_id')
        quantity_ordered = int(request.form.get('quantity', 0))
        
        if crop_id and quantity_ordered > 0:  
            crop = crops_collection.find_one({"_id": ObjectId(crop_id)})
            
            if crop and int(crop.get('quantity', 0)) >= quantity_ordered:
                total_price = quantity_ordered * crop.get('price', 0)
                
                order = {
                    'buyer': session['user']['name'],
                    'crop': {
                        'crop_name': crop.get('crop_name', 'Unknown'),
                        'quantity': quantity_ordered,
                        'price': crop.get('price', 0),
                        'total_price': total_price,
                        'image': crop.get('image', 'static/default_crop.jpg'),
                        'farmer': crop.get('farmer', 'Unknown')
                    }
                }
                orders_collection.insert_one(order)
                
                new_quantity = int(crop['quantity']) - quantity_ordered
                crops_collection.update_one(
                    {"_id": ObjectId(crop_id)},
                    {"$set": {"quantity": new_quantity}}
                )
                
                return redirect(url_for('buyers_home'))

    # Fetch crops and filter based on search query
    crops = list(crops_collection.find())

    if search_query:
        crops = [crop for crop in crops if 
                 search_query in crop.get('crop_name', '').lower() or 
                 search_query in crop.get('category', '').lower()]

    orders = list(orders_collection.find({'buyer': session['user']['name']}))

    return render_template('buyers/buyers_home.html', crops=crops, orders=orders)

# Orders Page
@app.route('/orders')
def orders():
    if 'user' not in session:
        return redirect(url_for('login'))

    orders = list(orders_collection.find())
    return render_template('farmer/orders.html', orders=orders)


from flask import render_template
from pymongo import MongoClient

@app.route('/buyers_dashboard')
def buyers_dashboard():
    # Connect to MongoDB
    client = MongoClient("mongodb://localhost:27017/")
    db = client["digital_crop_selling"]
    orders_collection = db["orders"]

    # Fetch all orders from the collection
    all_orders = list(orders_collection.find())

    return render_template('buyers/buyers_dashboard.html', orders=all_orders)


@app.route('/order_page')
def order_page():
    return render_template('buyers/order_page.html')

@app.route('/profile_page')
def profile_page():
    if 'user' not in session or session['user'].get('user_type') != 'buyer':
        return redirect(url_for('login'))  # Redirect if not logged in
    
    user = session['user']  # Get logged-in user details
    
    return render_template('buyers/profile_page.html', user=user)


@app.route('/edit_profile', methods=['GET', 'POST'])
def edit_profile():
    if 'user' not in session or session['user'].get('user_type') != 'buyer':
        return redirect(url_for('login'))
    
    user = session['user']
    
    if request.method == 'POST':
        name = request.form['name']
        phone = request.form['phone']
        email = request.form['email']

        # Update session data
        session['user']['name'] = name
        session['user']['phone'] = phone
        session['user']['email'] = email

        # Update database (assuming users are stored in MongoDB)
        users_collection.update_one(
            {'_id': ObjectId(user['_id'])},
            {'$set': {'name': name, 'phone': phone, 'email': email}}
        )

        return redirect(url_for('profile_page'))  # Redirect to profile after update
    
    return render_template('buyers/edit_profile.html', user=user)

# Logout
@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(debug=True)
