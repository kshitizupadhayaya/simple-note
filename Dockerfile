docker build -t my-python-app .
# Use official Python base image
FROM python:3.10-slim

# Set working directory inside container
WORKDIR /app

# Copy only requirements file first for caching
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Set default command to run your app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
