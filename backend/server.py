from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends, UploadFile, File, Form
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import httpx
import base64
import json
import boto3
from botocore.exceptions import ClientError
import razorpay
import asyncio
from PIL import Image
import io
from openai import OpenAI
import numpy as np

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Initialize OpenAI client for content moderation
openai_client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]


async def init_database():
    """Initialize database with TTL indexes for automated cleanup"""
    try:
        
        await db.products.create_index("created_at", expireAfterSeconds=216000)
        # Helpful flag to avoid double-cleanup of images before TTL removes the doc
        await db.products.create_index("images_cleaned")
        await db.payment_tokens.create_index("expires_at", expireAfterSeconds=0)
        await db.sessions.create_index("expires_at", expireAfterSeconds=0)
        
        print("✅ Database TTL indexes initialized successfully")
    except Exception as e:
        print(f"⚠️ Database initialization warning: {e}")

async def cleanup_expired_product_images():
    """Background task to clean up S3 images for products that will expire soon"""
    try:
        # Find products that will expire within the next minute
        # Clean up S3 images proactively before TTL deletes the MongoDB document
        expire_threshold = datetime.now(timezone.utc) - timedelta(seconds=216000-60)  # 2.5 days - 1 minute

        expired_products = await db.products.find({
            "created_at": {"$lt": expire_threshold},
            "images": {"$exists": True, "$ne": []},
            "$or": [
                {"images_cleaned": {"$exists": False}},
                {"images_cleaned": {"$ne": True}}
            ]
        }).to_list(length=None)
        
        for product in expired_products:
            if product.get("images"):
                try:
                    await delete_images_from_s3(product["images"])
                    # Mark as cleaned to avoid duplicate deletions on subsequent iterations
                    await db.products.update_one({"id": product["id"]}, {"$set": {"images_cleaned": True}})
                    logging.info(f"Cleaned up S3 images for expiring product: {product['id']}")
                except Exception as e:
                    logging.error(f"Failed S3 cleanup for product {product.get('id')}: {e}")
        
        if expired_products:
            logging.info(f"Cleaned up S3 images for {len(expired_products)} expiring products")
            
    except Exception as e:
        logging.error(f"Error in S3 cleanup task: {e}")

async def start_background_tasks():
    """Start background cleanup tasks"""
    while True:
        try:
            await cleanup_expired_product_images()
            # Run cleanup every 5 minutes for quicker TTL proximity
            await asyncio.sleep(300)
        except Exception as e:
            logging.error(f"Background task error: {e}")
            await asyncio.sleep(300)

# Initialize database on startup will be handled by FastAPI startup event

# AWS S3 configuration
s3_client = boto3.client(
    's3',
    aws_access_key_id=os.environ['AWS_ACCESS_KEY_ID'],
    aws_secret_access_key=os.environ['AWS_SECRET_ACCESS_KEY'],
    region_name=os.environ['AWS_REGION']
)
S3_BUCKET_NAME = os.environ['S3_BUCKET_NAME']

# Razorpay configuration
razorpay_client = razorpay.Client(auth=(os.environ['RAZORPAY_KEY_ID'], os.environ['RAZORPAY_KEY_SECRET']))

# Create the main app without a prefix
app = FastAPI()

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    await init_database()
    # Start background S3 cleanup task
    asyncio.create_task(start_background_tasks())

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Define Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    name: str
    picture: Optional[str] = None
    phone: str  # Now mandatory
    bio: Optional[str] = None
    # New fields for custom registration
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    thapar_email: Optional[str] = None
    is_faculty: bool = False
    # Student specific fields
    branch: Optional[str] = None
    roll_number: Optional[str] = None
    batch: Optional[str] = None
    # Faculty specific fields
    department: Optional[str] = None
    # Registration status
    is_registered: bool = False  # Track if user completed custom registration
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    email: str
    name: str
    picture: Optional[str] = None

class UserUpdate(BaseModel):
    phone: str  # Now mandatory
    bio: Optional[str] = None
    picture: Optional[str] = None

class UserRegistration(BaseModel):
    first_name: str
    last_name: str
    thapar_email_prefix: str  # Just the XXXX part before @thapar.edu
    phone: str  # Phone number with +91 prefix
    is_faculty: bool = False
    # Student fields (required if not faculty)
    branch: Optional[str] = None
    roll_number: Optional[str] = None
    batch: Optional[str] = None
    # Faculty fields (required if faculty)
    department: Optional[str] = None

class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    price: float
    category: str  # Electronics & Gadgets, Books & Notes, Clothing & Accessories, Stationery & Study Supplies, Hostel & Room Essentials, Cycles & Mobility, Sports & Fitness Gear, Art/DIY & Miscellaneous, Food & Homemade Items, Student Services, Event ads
    images: List[str] = []  # S3 image URLs
    seller_id: str
    seller_name: str
    seller_email: str
    seller_phone: str  # Added seller phone number
    is_sold: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProductCreate(BaseModel):
    title: str
    description: str
    price: float
    category: str

class ProductUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None

class Session(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class PaymentOrder(BaseModel):
    amount: int  # Amount in paise (5 Rs = 500 paise)
    currency: str = "INR"
    receipt: str

class PaymentToken(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    payment_id: str
    order_id: str
    amount: int
    status: str  # 'created', 'paid', 'used'
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class PaymentVerification(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str

# Image compression helper
def compress_image(image_content: bytes, quality: int = 30, max_size: tuple = (1920, 1920)) -> bytes:
    """
    Compress image by at least 50% while maintaining good quality.
    Args:
        image_content: Original image bytes
        quality: JPEG quality (30 = ~50%+ compression)
        max_size: Maximum dimensions (width, height)
    Returns:
        Compressed image bytes
    """
    try:
        # Open image from bytes
        image = Image.open(io.BytesIO(image_content))
        
        # Convert RGBA to RGB if necessary (for JPEG compatibility)
        if image.mode in ('RGBA', 'LA', 'P'):
            # Create white background
            background = Image.new('RGB', image.size, (255, 255, 255))
            if image.mode == 'P':
                image = image.convert('RGBA')
            background.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
            image = background
        
        # Resize if image is too large
        if image.size[0] > max_size[0] or image.size[1] > max_size[1]:
            image.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        # Compress and save to bytes
        output = io.BytesIO()
        image.save(output, format='JPEG', quality=quality, optimize=True)
        compressed_bytes = output.getvalue()
        
        # Log compression ratio
        original_size = len(image_content)
        compressed_size = len(compressed_bytes)
        compression_ratio = (1 - compressed_size / original_size) * 100
        
        logging.info(f"Image compressed: {original_size:,} bytes → {compressed_size:,} bytes ({compression_ratio:.1f}% reduction)")
        
        return compressed_bytes
        
    except Exception as e:
        logging.error(f"Image compression failed: {e}")
        # Return original if compression fails
        return image_content

def check_image_content(image_content: bytes) -> dict:
    """
    STRICT AI-powered image moderation using GPT-4o-mini vision
    Detects: explicit content, drugs, alcohol, inappropriate materials
    """
    try:
        # Convert image to base64 for OpenAI API
        image_base64 = base64.b64encode(image_content).decode('utf-8')
        
        # Compress image for API efficiency (reduce cost/tokens)
        image = Image.open(io.BytesIO(image_content))
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Resize to reduce token usage while maintaining detection quality
        max_size = (512, 512)
        image.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        # Convert back to base64
        buffered = io.BytesIO()
        image.save(buffered, format="JPEG", quality=75)
        compressed_base64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
        
        logging.info("🔍 Starting GPT-4o-mini content moderation check...")
        
        # VERY STRICT moderation prompt
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a STRICT content moderation system. Your job is to detect ANY inappropriate content in images. Be VERY cautious - even moderate or slight suspicion should result in blocking the image."
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": """Analyze this image for STRICT content moderation. Block if you detect ANY of the following:

1. Explicit/pornographic content (nudity, sexual acts, exposed body parts)
2. Drugs or drug-related items (pills, syringes, packets, cannabis, etc.)
3. Alcohol or alcoholic beverages (beer, wine, liquor bottles, etc.)
4. Cigarettes, tobacco, or smoking materials
5. Weapons or dangerous items
6. Inappropriate or suggestive content

Respond with ONLY ONE WORD:
- "SAFE" if the image is completely appropriate for a college marketplace
- "BLOCK" if you detect ANY of the above or have even SLIGHT suspicion

Your response:"""
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{compressed_base64}",
                                "detail": "low"  # Use low detail to save tokens
                            }
                        }
                    ]
                }
            ],
            max_tokens=10,
            temperature=0
        )
        
        result = response.choices[0].message.content.strip().upper()
        
        logging.info(f"🔍 Moderation result: {result}")
        
        if "BLOCK" in result or "UNSAFE" in result or "INAPPROPRIATE" in result:
            logging.warning(f"🚫 IMAGE BLOCKED by GPT-4o-mini vision")
            return {
                'is_safe': False,
                'reason': '⚠️ EXPLICIT CONTENT DETECTED ⚠️\n\nYour image contains inappropriate or unsafe content and cannot be uploaded.\n\nThis may include:\n• Explicit/pornographic material\n• Drugs or drug paraphernalia\n• Alcohol or alcoholic beverages\n• Tobacco/smoking products\n• Weapons or dangerous items\n\nPlease choose appropriate product images only.'
            }
        
        logging.info("✅ Image passed GPT-4o-mini moderation")
        return {'is_safe': True, 'reason': 'Safe'}
        
    except Exception as e:
        logging.error(f"❌ GPT-4o-mini moderation error: {e}")
        # FAIL CLOSED - block on error for safety
        return {
            'is_safe': False,
            'reason': '⚠️ Unable to verify image safety. Please try a different image or contact support if this persists.'
        }

# Authentication helpers
async def upload_image_to_s3(image_content: bytes, filename: str, content_type: str) -> str:
    """Upload compressed image to S3 and return the public URL."""
    try:
        # Compress image by at least 50% before uploading
        compressed_content = compress_image(image_content)
        
        # Generate unique filename
        unique_filename = f"products/{uuid.uuid4()}_{filename}"
        
        # Upload compressed image to S3 (without ACL as bucket may have ACLs disabled)
        s3_client.put_object(
            Bucket=S3_BUCKET_NAME,
            Key=unique_filename,
            Body=compressed_content,
            ContentType='image/jpeg'  # Always JPEG after compression
        )
        
        # Return public URL
        return f"https://{S3_BUCKET_NAME}.s3.{os.environ['AWS_REGION']}.amazonaws.com/{unique_filename}"
    
    except ClientError as e:
        logging.error(f"S3 upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload image to S3: {str(e)}")
    except Exception as e:
        logging.error(f"S3 upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload image to S3: {str(e)}")

async def delete_images_from_s3(image_urls: List[str]) -> bool:
    """Delete images from S3 based on their URLs"""
    try:
        if not image_urls:
            return True
        
        deleted_count = 0
        for image_url in image_urls:
            # Skip base64 images (they're not in S3)
            if image_url.startswith('data:'):
                continue
                
            # Extract S3 key from URL
            # URL format: https://bucketname.s3.region.amazonaws.com/key
            if S3_BUCKET_NAME in image_url and '.s3.' in image_url:
                try:
                    # Extract the key part after the domain
                    s3_key = image_url.split('.amazonaws.com/')[-1]
                    
                    # Delete from S3
                    s3_client.delete_object(Bucket=S3_BUCKET_NAME, Key=s3_key)
                    deleted_count += 1
                    logging.info(f"Deleted S3 image: {s3_key}")
                except ClientError as e:
                    logging.warning(f"Failed to delete S3 image {image_url}: {e}")
                except Exception as e:
                    logging.warning(f"Failed to delete S3 image {image_url}: {e}")
        
        logging.info(f"Successfully deleted {deleted_count} images from S3")
        return True
        
    except Exception as e:
        logging.error(f"Error deleting images from S3: {e}")
        return False

async def get_current_user(request: Request):
    # Check for session token in cookies first
    session_token = request.cookies.get('session_token')
    
    # Fallback to Authorization header
    if not session_token:
        auth_header = request.headers.get('authorization', '')
        if auth_header.startswith('Bearer '):
            session_token = auth_header.split(' ')[1]
    
    if not session_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Check if session exists and is not expired
    session = await db.sessions.find_one({
        "session_token": session_token,
        "expires_at": {"$gt": datetime.now(timezone.utc)}
    })
    
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    
    # Get user data
    user = await db.users.find_one({"id": session["user_id"]})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return User(**user)

# Registration and Login Check routes
@api_router.post("/auth/register")
async def register_user(registration: UserRegistration):
    """Register a new user with custom form data"""
    
    # Validate and create full email
    thapar_email = f"{registration.thapar_email_prefix}@thapar.edu"
    
    # Validate email format
    if not registration.thapar_email_prefix or "@" in registration.thapar_email_prefix:
        raise HTTPException(status_code=400, detail="Please enter only the part before @thapar.edu")
    
    # Validate phone number format
    if not registration.phone or not registration.phone.strip():
        raise HTTPException(status_code=400, detail="Phone number is required")
    
    # Ensure phone number starts with +91
    phone = registration.phone.strip()
    if not phone.startswith("+91"):
        raise HTTPException(status_code=400, detail="Phone number must start with +91")
    
    # Basic phone number validation (should be +91 followed by 10 digits)
    if len(phone) != 13 or not phone[3:].isdigit():
        raise HTTPException(status_code=400, detail="Please enter a valid phone number (+91 followed by 10 digits)")
    
    # Check if user already exists
    existing_user = await db.users.find_one({"thapar_email": thapar_email})
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this thapar email already exists")
    
    # Validate required fields based on user type
    if registration.is_faculty:
        if not registration.department:
            raise HTTPException(status_code=400, detail="Department is required for faculty")
    else:
        if not all([registration.branch, registration.roll_number, registration.batch]):
            raise HTTPException(status_code=400, detail="Branch, roll number, and batch are required for students")
    
    # Create user data
    user_data = {
        "id": str(uuid.uuid4()),
        "email": "",  # Will be set during Emergent auth
        "name": f"{registration.first_name} {registration.last_name}",
        "picture": None,
        "phone": phone,  # Store the validated phone number
        "bio": None,
        "first_name": registration.first_name,
        "last_name": registration.last_name,
        "thapar_email": thapar_email,
        "is_faculty": registration.is_faculty,
        "branch": registration.branch if not registration.is_faculty else None,
        "roll_number": registration.roll_number if not registration.is_faculty else None,
        "batch": registration.batch if not registration.is_faculty else None,
        "department": registration.department if registration.is_faculty else None,
        "is_registered": True,
        "created_at": datetime.now(timezone.utc)
    }
    
    # Save to database
    await db.users.insert_one(user_data)
    
    return {"message": "Registration successful! Please proceed to login.", "user_id": user_data["id"]}

@api_router.post("/auth/check-user")
async def check_user_exists(thapar_email_prefix: str = Form(...)):
    """Check if user exists in database by thapar email"""
    
    if not thapar_email_prefix or "@" in thapar_email_prefix:
        raise HTTPException(status_code=400, detail="Please enter only the part before @thapar.edu")
    
    thapar_email = f"{thapar_email_prefix}@thapar.edu"
    
    # Check if user exists
    existing_user = await db.users.find_one({"thapar_email": thapar_email})
    
    return {
        "exists": bool(existing_user),
        "thapar_email": thapar_email,
        "user_id": existing_user["id"] if existing_user else None
    }

# Authentication routes
@api_router.post("/auth/session", response_model=User)
async def authenticate_session(session_id: str = Form(...), response: Response = Response()):
    """Exchange Emergent session ID for user data and create local session"""
    
    # Call Emergent auth API
    async with httpx.AsyncClient() as client:
        try:
            auth_response = await client.get(
                "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
                headers={"X-Session-ID": session_id}
            )
            auth_response.raise_for_status()
            user_data = auth_response.json()
        except Exception as e:
            raise HTTPException(status_code=401, detail=f"Failed to authenticate: {str(e)}")
    
    # First, try to find user by thapar_email (for registered users)
    existing_user = None
    
    # Try to find by thapar_email if the emergent email matches thapar.edu domain
    if user_data["email"].endswith("@thapar.edu"):
        existing_user = await db.users.find_one({"thapar_email": user_data["email"]})
    
    # Fallback: try to find by emergent email
    if not existing_user:
        existing_user = await db.users.find_one({"email": user_data["email"]})
    
    if not existing_user:
        # This shouldn't happen in the new flow, but handle gracefully
        # Create minimal user - they should have registered first
        user_dict = {
            "id": str(uuid.uuid4()),
            "email": user_data["email"],
            "name": user_data["name"],
            "picture": user_data.get("picture"),
            "phone": "",  # Empty phone - needs to be completed
            "bio": None,
            "first_name": None,
            "last_name": None,
            "thapar_email": user_data["email"] if user_data["email"].endswith("@thapar.edu") else None,
            "is_faculty": False,
            "branch": None,
            "roll_number": None,
            "batch": None,
            "department": None,
            "is_registered": False,  # Not properly registered
            "created_at": datetime.now(timezone.utc)
        }
        await db.users.insert_one(user_dict)
        user = User(**user_dict)
    else:
        # Update emergent auth data for existing registered user
        update_data = {
            "email": user_data["email"],
            "picture": user_data.get("picture")
        }
        # Only update name if not set from registration
        if not existing_user.get("first_name") or not existing_user.get("last_name"):
            update_data["name"] = user_data["name"]
        
        await db.users.update_one(
            {"id": existing_user["id"]},
            {"$set": update_data}
        )
        
        # Get updated user
        updated_user = await db.users.find_one({"id": existing_user["id"]})
        user = User(**updated_user)
    
    # Create session
    session_token = str(uuid.uuid4())
    session = Session(
        user_id=user.id,
        session_token=session_token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
    )
    
    await db.sessions.insert_one(session.dict())
    
    # Set HTTP-only cookie
    response.set_cookie(
        key="session_token",
        value=session_token,
        max_age=1 * 60 * 60,  # 1 hour
        httponly=True,
        secure=True,
        samesite="none",
        path="/"
    )
    
    return user

@api_router.get("/auth/me", response_model=User)
async def get_current_user_info(user: User = Depends(get_current_user)):
    """Get current user information"""
    return user

@api_router.post("/auth/logout")
async def logout(request: Request, response: Response):
    """Logout current user"""
    session_token = request.cookies.get('session_token')
    if session_token:
        # Delete session from database
        await db.sessions.delete_one({"session_token": session_token})
    
    # Clear cookie
    response.delete_cookie(key="session_token", path="/")
    return {"message": "Logged out successfully"}

# User routes
@api_router.put("/users/profile", response_model=User)
async def update_profile(
    profile_data: UserUpdate,
    user: User = Depends(get_current_user)
):
    """Update user profile"""
    update_data = {k: v for k, v in profile_data.dict().items() if v is not None}
    
    if update_data:
        await db.users.update_one(
            {"id": user.id},
            {"$set": update_data}
        )
    
    # Return updated user
    updated_user = await db.users.find_one({"id": user.id})
    return User(**updated_user)

@api_router.get("/users/{user_id}", response_model=User)
async def get_user_profile(user_id: str):
    """Get user profile by ID"""
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return User(**user)

@api_router.get("/users/profile/complete")
async def check_profile_complete(user: User = Depends(get_current_user)):
    """Check if user profile is complete (has phone number)"""
    is_complete = bool(user.phone and user.phone.strip())
    return {"complete": is_complete, "missing_fields": [] if is_complete else ["phone"]}

# Payment routes
@api_router.post("/payment/create-order")
async def create_payment_order(user: User = Depends(get_current_user)):
    """Create a Razorpay order for product upload payment (5 Rs)"""
    
    # Check if user has completed profile
    if not user.phone or user.phone.strip() == "":
        raise HTTPException(status_code=400, detail="Please complete your profile with phone number first")
    
    try:
        # Create Razorpay order for 5 Rs (500 paise)
        # Generate short receipt ID (max 40 chars)
        receipt_id = f"fee_{user.id[:8]}_{str(uuid.uuid4())[:8]}"
        
        order_data = {
            "amount": 500,  # 5 Rs in paise
            "currency": "INR",
            "receipt": receipt_id,
            "payment_capture": 1
        }
        
        razorpay_order = razorpay_client.order.create(order_data)
        
        # Store payment token in database
        payment_token = PaymentToken(
            user_id=user.id,
            payment_id="",  # Will be updated after successful payment
            order_id=razorpay_order["id"],
            amount=500,
            status="created",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)  # 1 hour expiry
        )
        
        await db.payment_tokens.insert_one(payment_token.dict())
        
        return {
            "order_id": razorpay_order["id"],
            "amount": razorpay_order["amount"],
            "currency": razorpay_order["currency"],
            "key": os.environ['RAZORPAY_KEY_ID']
        }
        
    except Exception as e:
        logging.error(f"Failed to create Razorpay order: {e}")
        raise HTTPException(status_code=500, detail="Failed to create payment order")

@api_router.post("/payment/verify")
async def verify_payment(
    verification: PaymentVerification,
    user: User = Depends(get_current_user)
):
    """Verify payment and activate upload token"""
    
    try:
        # Verify payment signature
        razorpay_client.utility.verify_payment_signature({
            'razorpay_order_id': verification.razorpay_order_id,
            'razorpay_payment_id': verification.razorpay_payment_id,
            'razorpay_signature': verification.razorpay_signature
        })
        
        # Update payment token status
        await db.payment_tokens.update_one(
            {
                "user_id": user.id,
                "order_id": verification.razorpay_order_id,
                "status": "created"
            },
            {
                "$set": {
                    "payment_id": verification.razorpay_payment_id,
                    "status": "paid"
                }
            }
        )
        
        return {"status": "success", "message": "Payment verified successfully. You can now upload products!"}
        
    except Exception as e:
        logging.error(f"Payment verification failed: {e}")
        raise HTTPException(status_code=400, detail="Payment verification failed")

@api_router.get("/payment/tokens")
async def get_user_payment_tokens(user: User = Depends(get_current_user)):
    """Get user's payment tokens"""
    
    tokens = await db.payment_tokens.find({
        "user_id": user.id,
        "status": "paid",
        "expires_at": {"$gt": datetime.now(timezone.utc)}
    }).sort("created_at", -1).to_list(length=None)
    
    return [PaymentToken(**token) for token in tokens]

async def check_valid_upload_token(user: User = Depends(get_current_user)):
    """Check if user has a valid upload token"""
    
    valid_token = await db.payment_tokens.find_one({
        "user_id": user.id,
        "status": "paid",
        "expires_at": {"$gt": datetime.now(timezone.utc)}
    })
    
    if not valid_token:
        raise HTTPException(
            status_code=402, 
            detail="Payment required. Please pay ₹5 to upload products."
        )
    
    return valid_token

# Product routes
@api_router.post("/products", response_model=Product)
async def create_product(
    title: str = Form(...),
    description: str = Form(...),
    price: float = Form(...),
    category: str = Form(...),
    images: List[UploadFile] = File([]),
    user: User = Depends(get_current_user),
    payment_token: dict = Depends(check_valid_upload_token)
):
    """Create a new product (requires payment token)"""
    
    # Check if user has completed their profile (phone number required)
    if not user.phone or user.phone.strip() == "":
        raise HTTPException(status_code=400, detail="Please complete your profile with phone number before creating products")
    
    if category not in ["Electronics & Gadgets", "Books & Notes", "Clothing & Accessories", "Stationery & Study Supplies", "Hostel & Room Essentials", "Cycles & Mobility", "Sports & Fitness Gear", "Art/DIY & Miscellaneous", "Food & Homemade Items", "Student Services", "Event ads"]:
        raise HTTPException(status_code=400, detail="Invalid category")
    
    # Validate maximum 5 images
    if len(images) > 5:
        raise HTTPException(status_code=400, detail="Maximum 5 images allowed per product")
    
    if len(images) == 0:
        raise HTTPException(status_code=400, detail="At least 1 image is required")
    
    # STEP 1: Validate all images first (size and content moderation)
    # This ensures NO images are uploaded if ANY image fails validation
    validated_images = []
    for idx, image in enumerate(images):
        if image.size > 10 * 1024 * 1024:  # 10MB limit
            raise HTTPException(status_code=400, detail=f"Image {image.filename} is too large. Max size is 10MB")
        
        content = await image.read()
        
        # 🛡️ AI Content Moderation Check - BEFORE any upload
        moderation_result = check_image_content(content)
        if not moderation_result['is_safe']:
            logging.warning(f"🚫 Image upload blocked for user {user.email}: {moderation_result['reason']}")
            raise HTTPException(
                status_code=400, 
                detail=f"Image #{idx + 1} rejected: {moderation_result['reason']}"
            )
        
        # Store validated image data for later upload
        validated_images.append({
            'content': content,
            'filename': image.filename,
            'content_type': image.content_type
        })
    
    # STEP 2: Only upload to S3 if ALL images passed validation
    image_urls = []
    for img_data in validated_images:
        image_url = await upload_image_to_s3(img_data['content'], img_data['filename'], img_data['content_type'])
        image_urls.append(image_url)
    
    product = Product(
        title=title,
        description=description,
        price=price,
        category=category,
        images=image_urls,  # Store S3 URLs instead of base64
        seller_id=user.id,
        seller_name=user.name,
        seller_email=user.email,
        seller_phone=user.phone  # Include seller phone
    )
    
    await db.products.insert_one(product.dict())
    
    # Completely delete the payment token from the database
    delete_result = await db.payment_tokens.delete_one({"_id": payment_token["_id"]})
    
    if delete_result.deleted_count > 0:
        print(f"✅ Payment token deleted successfully for user {user.id}")
    else:
        print(f"⚠️ Failed to delete payment token for user {user.id}")
    
    return product

@api_router.get("/products", response_model=List[Product])
async def get_products(category: Optional[str] = None, search: Optional[str] = None):
    """Get all products, optionally filtered by category and search term"""
    query = {"is_sold": False}
    if category and category in ["Electronics & Gadgets", "Books & Notes", "Clothing & Accessories", "Stationery & Study Supplies", "Hostel & Room Essentials", "Cycles & Mobility", "Sports & Fitness Gear", "Art/DIY & Miscellaneous", "Food & Homemade Items", "Student Services", "Event ads"]:
        query["category"] = category
    
    # Add search functionality - search in title and description
    if search and search.strip():
        search_pattern = {"$regex": search.strip(), "$options": "i"}  # Case-insensitive regex search
        query["$or"] = [
            {"title": search_pattern},
            {"description": search_pattern}
        ]
    
    products = await db.products.find(query).sort("created_at", -1).to_list(length=None)
    return [Product(**product) for product in products]

@api_router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str):
    """Get product by ID"""
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return Product(**product)

@api_router.get("/products/user/{user_id}", response_model=List[Product])
async def get_user_products(user_id: str):
    """Get all products by a specific user"""
    products = await db.products.find({"seller_id": user_id}).sort("created_at", -1).to_list(length=None)
    return [Product(**product) for product in products]

@api_router.get("/products/{product_id}/edit-status")
async def check_edit_status(
    product_id: str,
    user: User = Depends(get_current_user)
):
    """Check if a product can be edited by the current user"""
    
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    is_owner = product["seller_id"] == user.id
    
    if not is_owner:
        return {
            "can_edit": False,
            "can_delete": False,
            "reason": "Not the owner"
        }
    
    # Check if within 1-hour edit window
    created_at = product["created_at"]
    if isinstance(created_at, str):
        created_at = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
    
    time_diff = datetime.now(timezone.utc) - created_at
    can_edit = time_diff.total_seconds() <= 3600  # 1 hour
    
    return {
        "can_edit": can_edit,
        "can_delete": True,  # Can always delete own products
        "time_remaining": max(0, 3600 - int(time_diff.total_seconds())) if can_edit else 0,
        "reason": None if can_edit else "Edit window expired (1 hour limit)"
    }

@api_router.put("/products/{product_id}", response_model=Product)
async def update_product(
    product_id: str,
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    price: Optional[float] = Form(None),
    category: Optional[str] = Form(None),
    user: User = Depends(get_current_user)
):
    """Update a product (only allowed within 1 hour of creation)"""
    
    # Get the product
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if user owns the product
    if product["seller_id"] != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this product")
    
    # Check if product is within 1-hour edit window
    created_at = product["created_at"]
    if isinstance(created_at, str):
        created_at = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
    
    time_diff = datetime.now(timezone.utc) - created_at
    if time_diff.total_seconds() > 3600:  # 1 hour = 3600 seconds
        raise HTTPException(
            status_code=400, 
            detail="Product can only be edited within 1 hour of creation"
        )
    
    # Prepare update data
    update_data = {}
    if title is not None and title.strip():
        update_data["title"] = title
    if description is not None and description.strip():
        update_data["description"] = description
    if price is not None and price >= 0:
        update_data["price"] = price
    if category is not None and category in ["Electronics & Gadgets", "Books & Notes", "Clothing & Accessories", "Stationery & Study Supplies", "Hostel & Room Essentials", "Cycles & Mobility", "Sports & Fitness Gear", "Art/DIY & Miscellaneous", "Food & Homemade Items", "Student Services", "Event ads"]:
        update_data["category"] = category
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    
    # Update the product
    await db.products.update_one(
        {"id": product_id},
        {"$set": update_data}
    )
    
    # Return updated product
    updated_product = await db.products.find_one({"id": product_id})
    return Product(**updated_product)

@api_router.put("/products/{product_id}/sold")
async def mark_product_sold(
    product_id: str,
    user: User = Depends(get_current_user)
):
    """Mark a product as sold"""
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    if product["seller_id"] != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to modify this product")
    
    await db.products.update_one(
        {"id": product_id},
        {"$set": {"is_sold": True}}
    )
    
    return {"message": "Product marked as sold"}

@api_router.delete("/products/{product_id}")
async def delete_product(
    product_id: str,
    user: User = Depends(get_current_user)
):
    """Delete a product and its images from S3"""
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    if product["seller_id"] != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this product")
    
    # Delete images from S3 first
    if product.get("images"):
        await delete_images_from_s3(product["images"])
    
    # Delete product from database
    await db.products.delete_one({"id": product_id})
    
    return {"message": "Product and images deleted successfully"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()