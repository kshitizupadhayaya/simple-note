from fastapi import FastAPI, HTTPException, Cookie, Response, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional, List
import uuid
import hashlib
from datetime import datetime
import os
from motor.motor_asyncio import AsyncIOMotorClient
import asyncio

app = FastAPI(title="Simple Notes App")

# MongoDB configuration
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb+srv://kshitiz:goandread@fastapi.t4e8qu1.mongodb.net/notes?retryWrites=true&w=majority")
DATABASE_NAME = "notes"

# MongoDB client and database
client = None
db = None

# Collections
users_collection = None
sessions_collection = None
notes_collection = None

@app.on_event("startup")
async def startup_db_client():
    global client, db, users_collection, sessions_collection, notes_collection
    client = AsyncIOMotorClient(MONGODB_URL)
    db = client[DATABASE_NAME]
    users_collection = db.users
    sessions_collection = db.sessions  
    notes_collection = db.notes
    
    # Create indexes for better performance
    await users_collection.create_index("username", unique=True)
    await sessions_collection.create_index("session_id", unique=True)
    await notes_collection.create_index([("user_id", 1), ("created_at", -1)])
    
    print("Connected to MongoDB Atlas!")

@app.on_event("shutdown")
async def shutdown_db_client():
    if client:
        client.close()
        print("Disconnected from MongoDB Atlas!")

# Models
class UserRegister(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

class NoteCreate(BaseModel):
    title: str
    content: str

class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None

# Helper functions
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

async def get_current_user(session_id: Optional[str]):
    if not session_id:
        return None
    
    session = await sessions_collection.find_one({"session_id": session_id})
    return session

# Auth endpoints
@app.post("/api/register")
async def register(user: UserRegister, response: Response):
    # Check if username already exists
    existing_user = await users_collection.find_one({"username": user.username})
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")
    
    user_id = str(uuid.uuid4())
    
    # Create user document
    user_doc = {
        "user_id": user_id,
        "username": user.username,
        "password_hash": hash_password(user.password),
        "created_at": datetime.now()
    }
    
    await users_collection.insert_one(user_doc)
    
    # Create session
    session_id = str(uuid.uuid4())
    session_doc = {
        "session_id": session_id,
        "user_id": user_id,
        "username": user.username,
        "created_at": datetime.now()
    }
    
    await sessions_collection.insert_one(session_doc)
    
    response.set_cookie(key="session_id", value=session_id, httponly=True)
    return {"message": "User registered successfully", "username": user.username}

@app.post("/api/login")
async def login(user: UserLogin, response: Response):
    # Find user by username
    stored_user = await users_collection.find_one({"username": user.username})
    if not stored_user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    # Verify password
    if stored_user["password_hash"] != hash_password(user.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    # Create session
    session_id = str(uuid.uuid4())
    session_doc = {
        "session_id": session_id,
        "user_id": stored_user["user_id"],
        "username": user.username,
        "created_at": datetime.now()
    }
    
    await sessions_collection.insert_one(session_doc)
    
    response.set_cookie(key="session_id", value=session_id, httponly=True)
    return {"message": "Login successful", "username": user.username}

@app.post("/api/logout")
async def logout(response: Response, session_id: str = Cookie(None)):
    if session_id:
        await sessions_collection.delete_one({"session_id": session_id})
    response.delete_cookie(key="session_id")
    return {"message": "Logged out successfully"}

@app.get("/api/me")
async def get_current_user_info(session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"username": current_user["username"]}

# Notes endpoints
@app.post("/api/notes")
async def create_note(note: NoteCreate, session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    note_id = str(uuid.uuid4())
    now = datetime.now()
    
    note_doc = {
        "note_id": note_id,
        "user_id": current_user["user_id"],
        "title": note.title,
        "content": note.content,
        "created_at": now,
        "updated_at": now
    }
    
    await notes_collection.insert_one(note_doc)
    
    # Return note without MongoDB's _id field
    note_doc.pop("_id", None)
    note_doc["id"] = note_doc["note_id"]
    note_doc["created_at"] = note_doc["created_at"].isoformat()
    note_doc["updated_at"] = note_doc["updated_at"].isoformat()
    
    return note_doc

@app.get("/api/notes")
async def get_notes(session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Find all notes for the current user, sorted by created_at descending
    cursor = notes_collection.find(
        {"user_id": current_user["user_id"]}
    ).sort("created_at", -1)
    
    user_notes = []
    async for note in cursor:
        note.pop("_id", None)  # Remove MongoDB's _id field
        note["id"] = note["note_id"]
        note["created_at"] = note["created_at"].isoformat()
        note["updated_at"] = note["updated_at"].isoformat()
        user_notes.append(note)
    
    return user_notes

@app.get("/api/notes/{note_id}")
async def get_note(note_id: str, session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    note = await notes_collection.find_one({"note_id": note_id})
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    if note["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    note.pop("_id", None)
    note["id"] = note["note_id"]
    note["created_at"] = note["created_at"].isoformat()
    note["updated_at"] = note["updated_at"].isoformat()
    
    return note

@app.put("/api/notes/{note_id}")
async def update_note(note_id: str, note_update: NoteUpdate, session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    note = await notes_collection.find_one({"note_id": note_id})
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    if note["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Prepare update data
    update_data = {"updated_at": datetime.now()}
    if note_update.title is not None:
        update_data["title"] = note_update.title
    if note_update.content is not None:
        update_data["content"] = note_update.content
    
    # Update the note
    await notes_collection.update_one(
        {"note_id": note_id},
        {"$set": update_data}
    )
    
    # Return updated note
    updated_note = await notes_collection.find_one({"note_id": note_id})
    updated_note.pop("_id", None)
    updated_note["id"] = updated_note["note_id"]
    updated_note["created_at"] = updated_note["created_at"].isoformat()
    updated_note["updated_at"] = updated_note["updated_at"].isoformat()
    
    return updated_note

@app.delete("/api/notes/{note_id}")
async def delete_note(note_id: str, session_id: str = Cookie(None)):
    current_user = await get_current_user(session_id)
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    note = await notes_collection.find_one({"note_id": note_id})
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    
    if note["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    await notes_collection.delete_one({"note_id": note_id})
    return {"message": "Note deleted successfully"}

# Health check endpoint
@app.get("/api/health")
async def health_check():
    try:
        # Test database connection
        await db.command("ping")
        return {"status": "healthy", "database": "connected", "db_name": "notes"}
    except Exception as e:
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}

# Serve static files and frontend
@app.get("/", response_class=HTMLResponse)
async def read_root():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Simple Notes App</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background-color: #f5f5f5;
                color: #333;
            }
            
            .container {
                max-width: 800px;
                margin: 0 auto;
                padding: 20px;
            }
            
            .header {
                background: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                margin-bottom: 20px;
                display: flex;
                justify-content: space-between;
                align-items: center;
            }
            
            .auth-section, .notes-section {
                background: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                margin-bottom: 20px;
            }
            
            .form-group {
                margin-bottom: 15px;
            }
            
            label {
                display: block;
                margin-bottom: 5px;
                font-weight: 500;
            }
            
            input, textarea {
                width: 100%;
                padding: 10px;
                border: 1px solid #ddd;
                border-radius: 4px;
                font-size: 14px;
            }
            
            textarea {
                min-height: 100px;
                resize: vertical;
            }
            
            button {
                background: #007bff;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 4px;
                cursor: pointer;
                font-size: 14px;
                margin-right: 10px;
            }
            
            button:hover {
                background: #0056b3;
            }
            
            button.secondary {
                background: #6c757d;
            }
            
            button.secondary:hover {
                background: #545b62;
            }
            
            button.danger {
                background: #dc3545;
            }
            
            button.danger:hover {
                background: #c82333;
            }
            
            .note-item {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 15px;
                margin-bottom: 10px;
                background: #f8f9fa;
            }
            
            .note-title {
                font-weight: bold;
                margin-bottom: 5px;
            }
            
            .note-content {
                margin-bottom: 10px;
                white-space: pre-wrap;
            }
            
            .note-meta {
                font-size: 12px;
                color: #666;
                margin-bottom: 10px;
            }
            
            .note-actions {
                display: flex;
                gap: 10px;
            }
            
            .hidden {
                display: none;
            }
            
            .tabs {
                display: flex;
                margin-bottom: 20px;
            }
            
            .tab {
                padding: 10px 20px;
                background: #e9ecef;
                border: none;
                cursor: pointer;
                border-radius: 4px 4px 0 0;
                margin-right: 5px;
            }
            
            .tab.active {
                background: #007bff;
                color: white;
            }
            
            .status-indicator {
                display: inline-block;
                width: 10px;
                height: 10px;
                border-radius: 50%;
                margin-right: 5px;
            }
            
            .status-connected {
                background-color: #28a745;
            }
            
            .status-disconnected {
                background-color: #dc3545;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>📝 Simple Notes App</h1>
                <div>
                    <span id="db-status">
                        <span class="status-indicator status-connected"></span>
                        MongoDB Connected
                    </span>
                    <div id="user-info" class="hidden" style="margin-top: 10px;">
                        <span id="username-display"></span>
                        <button onclick="logout()">Logout</button>
                    </div>
                </div>
            </div>
            
            <!-- Authentication Section -->
            <div id="auth-section" class="auth-section">
                <div class="tabs">
                    <button class="tab active" onclick="showTab('login')">Login</button>
                    <button class="tab" onclick="showTab('register')">Register</button>
                </div>
                
                <div id="login-form">
                    <h2>Login</h2>
                    <div class="form-group">
                        <label for="login-username">Username:</label>
                        <input type="text" id="login-username" required>
                    </div>
                    <div class="form-group">
                        <label for="login-password">Password:</label>
                        <input type="password" id="login-password" required>
                    </div>
                    <button onclick="login()">Login</button>
                </div>
                
                <div id="register-form" class="hidden">
                    <h2>Register</h2>
                    <div class="form-group">
                        <label for="register-username">Username:</label>
                        <input type="text" id="register-username" required>
                    </div>
                    <div class="form-group">
                        <label for="register-password">Password:</label>
                        <input type="password" id="register-password" required>
                    </div>
                    <button onclick="register()">Register</button>
                </div>
            </div>
            
            <!-- Notes Section -->
            <div id="notes-section" class="notes-section hidden">
                <h2>My Notes</h2>
                
                <!-- Create Note Form -->
                <div id="create-note-form">
                    <h3>Create New Note</h3>
                    <div class="form-group">
                        <label for="note-title">Title:</label>
                        <input type="text" id="note-title" required>
                    </div>
                    <div class="form-group">
                        <label for="note-content">Content:</label>
                        <textarea id="note-content" required></textarea>
                    </div>
                    <button onclick="createNote()">Create Note</button>
                    <button class="secondary" onclick="cancelEdit()">Cancel</button>
                </div>
                
                <!-- Edit Note Form -->
                <div id="edit-note-form" class="hidden">
                    <h3>Edit Note</h3>
                    <div class="form-group">
                        <label for="edit-note-title">Title:</label>
                        <input type="text" id="edit-note-title" required>
                    </div>
                    <div class="form-group">
                        <label for="edit-note-content">Content:</label>
                        <textarea id="edit-note-content" required></textarea>
                    </div>
                    <button onclick="updateNote()">Update Note</button>
                    <button class="secondary" onclick="cancelEdit()">Cancel</button>
                </div>
                
                <!-- Notes List -->
                <div id="notes-list">
                    <h3>Your Notes</h3>
                    <div id="notes-container"></div>
                </div>
            </div>
        </div>
        
        <script>
            let currentEditingNoteId = null;
            
            // Check if user is logged in on page load
            window.onload = function() {
                checkAuth();
                checkDatabaseStatus();
            };
            
            async function checkDatabaseStatus() {
                try {
                    const response = await fetch('/api/health');
                    const data = await response.json();
                    const statusElement = document.getElementById('db-status');
                    
                    if (data.status === 'healthy') {
                        statusElement.innerHTML = '<span class="status-indicator status-connected"></span>MongoDB Connected';
                    } else {
                        statusElement.innerHTML = '<span class="status-indicator status-disconnected"></span>MongoDB Disconnected';
                    }
                } catch (error) {
                    document.getElementById('db-status').innerHTML = '<span class="status-indicator status-disconnected"></span>MongoDB Disconnected';
                }
            }
            
            async function checkAuth() {
                try {
                    const response = await fetch('/api/me');
                    if (response.ok) {
                        const data = await response.json();
                        showNotesSection(data.username);
                        loadNotes();
                    }
                } catch (error) {
                    console.log('Not authenticated');
                }
            }
            
            function showTab(tab) {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                event.target.classList.add('active');
                
                if (tab === 'login') {
                    document.getElementById('login-form').classList.remove('hidden');
                    document.getElementById('register-form').classList.add('hidden');
                } else {
                    document.getElementById('login-form').classList.add('hidden');
                    document.getElementById('register-form').classList.remove('hidden');
                }
            }
            
            async function login() {
                const username = document.getElementById('login-username').value;
                const password = document.getElementById('login-password').value;
                
                try {
                    const response = await fetch('/api/login', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ username, password }),
                    });
                    
                    if (response.ok) {
                        const data = await response.json();
                        showNotesSection(data.username);
                        loadNotes();
                    } else {
                        const error = await response.json();
                        alert(error.detail);
                    }
                } catch (error) {
                    alert('Login failed');
                }
            }
            
            async function register() {
                const username = document.getElementById('register-username').value;
                const password = document.getElementById('register-password').value;
                
                try {
                    const response = await fetch('/api/register', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ username, password }),
                    });
                    
                    if (response.ok) {
                        const data = await response.json();
                        showNotesSection(data.username);
                        loadNotes();
                    } else {
                        const error = await response.json();
                        alert(error.detail);
                    }
                } catch (error) {
                    alert('Registration failed');
                }
            }
            
            async function logout() {
                try {
                    await fetch('/api/logout', { method: 'POST' });
                    showAuthSection();
                } catch (error) {
                    console.error('Logout failed');
                }
            }
            
            function showNotesSection(username) {
                document.getElementById('auth-section').classList.add('hidden');
                document.getElementById('notes-section').classList.remove('hidden');
                document.getElementById('user-info').classList.remove('hidden');
                document.getElementById('username-display').textContent = `Welcome, ${username}!`;
            }
            
            function showAuthSection() {
                document.getElementById('auth-section').classList.remove('hidden');
                document.getElementById('notes-section').classList.add('hidden');
                document.getElementById('user-info').classList.add('hidden');
                
                // Clear form fields
                document.getElementById('login-username').value = '';
                document.getElementById('login-password').value = '';
                document.getElementById('register-username').value = '';
                document.getElementById('register-password').value = '';
            }
            
            async function createNote() {
                const title = document.getElementById('note-title').value;
                const content = document.getElementById('note-content').value;
                
                if (!title || !content) {
                    alert('Please fill in both title and content');
                    return;
                }
                
                try {
                    const response = await fetch('/api/notes', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ title, content }),
                    });
                    
                    if (response.ok) {
                        document.getElementById('note-title').value = '';
                        document.getElementById('note-content').value = '';
                        loadNotes();
                    } else {
                        alert('Failed to create note');
                    }
                } catch (error) {
                    alert('Failed to create note');
                }
            }
            
            async function loadNotes() {
                try {
                    const response = await fetch('/api/notes');
                    if (response.ok) {
                        const notes = await response.json();
                        displayNotes(notes);
                    }
                } catch (error) {
                    console.error('Failed to load notes');
                }
            }
            
            function displayNotes(notes) {
                const container = document.getElementById('notes-container');
                
                if (notes.length === 0) {
                    container.innerHTML = '<p>No notes yet. Create your first note above!</p>';
                    return;
                }
                
                container.innerHTML = notes.map(note => `
                    <div class="note-item">
                        <div class="note-title">${escapeHtml(note.title)}</div>
                        <div class="note-content">${escapeHtml(note.content)}</div>
                        <div class="note-meta">
                            Created: ${new Date(note.created_at).toLocaleString()}
                            ${note.updated_at !== note.created_at ? `| Updated: ${new Date(note.updated_at).toLocaleString()}` : ''}
                        </div>
                        <div class="note-actions">
                            <button onclick="editNote('${note.id}')">Edit</button>
                            <button class="danger" onclick="deleteNote('${note.id}')">Delete</button>
                        </div>
                    </div>
                `).join('');
            }
            
            async function editNote(noteId) {
                try {
                    const response = await fetch(`/api/notes/${noteId}`);
                    if (response.ok) {
                        const note = await response.json();
                        currentEditingNoteId = noteId;
                        
                        document.getElementById('edit-note-title').value = note.title;
                        document.getElementById('edit-note-content').value = note.content;
                        
                        document.getElementById('create-note-form').classList.add('hidden');
                        document.getElementById('edit-note-form').classList.remove('hidden');
                    }
                } catch (error) {
                    alert('Failed to load note for editing');
                }
            }
            
            async function updateNote() {
                if (!currentEditingNoteId) return;
                
                const title = document.getElementById('edit-note-title').value;
                const content = document.getElementById('edit-note-content').value;
                
                if (!title || !content) {
                    alert('Please fill in both title and content');
                    return;
                }
                
                try {
                    const response = await fetch(`/api/notes/${currentEditingNoteId}`, {
                        method: 'PUT',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ title, content }),
                    });
                    
                    if (response.ok) {
                        cancelEdit();
                        loadNotes();
                    } else {
                        alert('Failed to update note');
                    }
                } catch (error) {
                    alert('Failed to update note');
                }
            }
            
            function cancelEdit() {
                currentEditingNoteId = null;
                document.getElementById('create-note-form').classList.remove('hidden');
                document.getElementById('edit-note-form').classList.add('hidden');
                
                // Clear create form
                document.getElementById('note-title').value = '';
                document.getElementById('note-content').value = '';
            }
            
            async function deleteNote(noteId) {
                if (!confirm('Are you sure you want to delete this note?')) {
                    return;
                }
                
                try {
                    const response = await fetch(`/api/notes/${noteId}`, {
                        method: 'DELETE',
                    });
                    
                    if (response.ok) {
                        loadNotes();
                    } else {
                        alert('Failed to delete note');
                    }
                } catch (error) {
                    alert('Failed to delete note');
                }
            }
            
            function escapeHtml(text) {
                const div = document.createElement('div');
                div.textContent = text;
                return div.innerHTML;
            }
        </script>
    </body>
    </html>
    """

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
