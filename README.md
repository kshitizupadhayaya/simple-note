# Simple Notes App with MongoDB Atlas

A simple FastAPI application with user authentication and note management, connected to MongoDB Atlas.

## Features

- User registration and login
- Create, read, update, and delete notes
- View note history
- Simple web interface
- Session-based authentication
- MongoDB Atlas integration
- Database connection status indicator

## Setup

1. **MongoDB Atlas Setup:**
   - Create a MongoDB Atlas account at https://www.mongodb.com/atlas
   - Create a new cluster
   - Create a database user with read/write permissions
   - Get your connection string from the "Connect" button
   - Replace the connection string in the environment variable

2. **Environment Variables:**
   - Copy `.env.example` to `.env`
   - Update the `MONGODB_URL` with your actual MongoDB Atlas connection string:
   \`\`\`
   MONGODB_URL=mongodb+srv://kshitiz:goandread@fastapi.t4e8qu1.mongodb.net/notes?retryWrites=true&w=majority
   \`\`\`

3. **Install dependencies:**
   \`\`\`bash
   pip install -r requirements.txt
   \`\`\`

4. **Run the application:**
   \`\`\`bash
   python main.py
   \`\`\`

5. **Open your browser and go to `http://localhost:8000`**

## MongoDB Collections

The application creates three collections in your "notes" database:

1. **users** - Stores user accounts (username, password hash, user_id)
2. **sessions** - Stores active user sessions
3. **notes** - Stores user notes with timestamps

## Environment Variables

- `MONGODB_URL` - Your MongoDB Atlas connection string

## Usage

1. Register a new account or login with existing credentials
2. Create notes with title and content
3. View all your notes in chronological order (newest first)
4. Edit or delete existing notes
5. Database connection status is shown in the header
6. Logout when done

## API Endpoints

### Authentication
- `POST /api/register` - Register a new user
- `POST /api/login` - Login user
- `POST /api/logout` - Logout user
- `GET /api/me` - Get current user info

### Notes
- `POST /api/notes` - Create a new note
- `GET /api/notes` - Get all user's notes
- `GET /api/notes/{note_id}` - Get specific note
- `PUT /api/notes/{note_id}` - Update note
- `DELETE /api/notes/{note_id}` - Delete note

### Health
- `GET /api/health` - Check database connection status

## Database Schema

### Users Collection
\`\`\`json
{
  "user_id": "uuid",
  "username": "string",
  "password_hash": "string",
  "created_at": "datetime"
}
\`\`\`

### Sessions Collection
\`\`\`json
{
  "session_id": "uuid",
  "user_id": "uuid",
  "username": "string",
  "created_at": "datetime"
}
\`\`\`

### Notes Collection
\`\`\`json
{
  "note_id": "uuid",
  "user_id": "uuid",
  "title": "string",
  "content": "string",
  "created_at": "datetime",
  "updated_at": "datetime"
}
\`\`\`

## Security Features

- Password hashing using SHA-256
- Session-based authentication with HTTP-only cookies
- User isolation (users can only access their own notes)
- Database indexes for performance
- Input validation and error handling

## Production Considerations

For production deployment, consider:
- Using stronger password hashing (bcrypt, scrypt, or Argon2)
- Adding rate limiting
- Implementing HTTPS
- Adding input sanitization
- Using environment variables for all configuration
- Adding logging and monitoring
- Implementing proper error handling
- Adding data validation
\`\`\`

\`\`\`python file="scripts/setup_database.py"
"""
Script to set up MongoDB Atlas database with proper indexes and initial configuration
"""
import asyncio
import os
from motor.motor_asyncio import AsyncIOMotorClient

async def setup_database():
    # MongoDB configuration
    MONGODB_URL = os.getenv("MONGODB_URL", "mongodb+srv://username:password@cluster.mongodb.net/notesapp?retryWrites=true&w=majority")
    DATABASE_NAME = "notesapp"
    
    print("Connecting to MongoDB Atlas...")
    client = AsyncIOMotorClient(MONGODB_URL)
    db = client[DATABASE_NAME]
    
    try:
        # Test connection
        await db.command("ping")
        print("✅ Successfully connected to MongoDB Atlas!")
        
        # Create collections and indexes
        users_collection = db.users
        sessions_collection = db.sessions
        notes_collection = db.notes
        
        print("Creating indexes...")
        
        # Create indexes for better performance
        await users_collection.create_index("username", unique=True)
        print("✅ Created unique index on users.username")
        
        await users_collection.create_index("user_id", unique=True)
        print("✅ Created unique index on users.user_id")
        
        await sessions_collection.create_index("session_id", unique=True)
        print("✅ Created unique index on sessions.session_id")
        
        await sessions_collection.create_index("user_id")
        print("✅ Created index on sessions.user_id")
        
        await notes_collection.create_index("note_id", unique=True)
        print("✅ Created unique index on notes.note_id")
        
        await notes_collection.create_index([("user_id", 1), ("created_at", -1)])
        print("✅ Created compound index on notes.user_id and notes.created_at")
        
        # List all indexes to verify
        print("\n📋 Database indexes:")
        for collection_name in ["users", "sessions", "notes"]:
            collection = db[collection_name]
            indexes = await collection.list_indexes().to_list(length=None)
            print(f"\n{collection_name} collection indexes:")
            for index in indexes:
                print(f"  - {index['name']}: {index.get('key', {})}")
        
        print("\n🎉 Database setup completed successfully!")
        
    except Exception as e:
        print(f"❌ Error setting up database: {e}")
    finally:
        client.close()

if __name__ == "__main__":
    asyncio.run(setup_database())
