FROM python:3.12-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY agent ./agent
COPY tools ./tools
COPY SECOND-KNOWLEDGE-BRAIN.md .

# Expose port
EXPOSE 7890

# Command to run the application
CMD ["python", "-m", "agent.main", "serve"]
