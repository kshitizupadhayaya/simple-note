import os
from pymongo import MongoClient

MONGODB_URL = os.getenv("MONGODB_URL", "mongodb+srv://kshitiz:goandread@fastapi.t4e8qu1.mongodb.net/notes?retryWrites=true&w=majority")
DATABASE_NAME = "notes"

client = MongoClient(MONGODB_URL)
database = client[DATABASE_NAME]

def setup_database():
    """
    Sets up the MongoDB database with initial collections and indexes.
    """
    try:
        # Example: Create a 'notes' collection if it doesn't exist
        notes_collection = database["notes"]
        notes_collection.create_index("title")  # Example index

        print("Database setup complete.")

    except Exception as e:
        print(f"Error setting up database: {e}")

if __name__ == "__main__":
    setup_database()
