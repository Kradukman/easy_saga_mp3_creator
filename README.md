# Easy Saga MP3 Creator

This is a full-stack application with a Flask backend and Vue.js frontend.

## Project Structure

```
.
├── backend/          # Flask API backend
│   ├── app.py        # Main Flask application
│   ├── requirements.txt  # Python dependencies
│   └── Dockerfile    # Docker configuration for backend
├── frontend/         # Vue.js frontend
│   ├── src/          # Source code
│   ├── package.json  # Node.js dependencies
│   └── Dockerfile    # Docker configuration for frontend
└── docker-compose.yml # Docker Compose configuration
```

## Getting Started

### Prerequisites

- Docker and Docker Compose installed

### Running the Application

1. Clone this repository
2. Navigate to the project root directory
3. Run the following command:

```bash
docker-compose up
```

This will start both the backend (Flask API on port 5000) and frontend (Vue.js app on port 8080).

### Backend API Endpoints

- `GET /` - Welcome message
- `GET /api/songs` - Get all songs
- `GET /api/songs/{id}` - Get a specific song
- `POST /api/songs` - Create a new song

### Frontend

The Vue.js frontend will be available at http://localhost:8080

## Development

### Backend Development

To develop the backend:
1. Make changes to files in the `backend/` directory
2. Run `docker-compose up` to see changes

### Frontend Development

To develop the frontend:
1. Make changes to files in the `frontend/src/` directory
2. Run `docker-compose up` to see changes

## Deployment

For production deployment, you can:
1. Build the Docker images: `docker-compose build`
2. Deploy using your preferred container orchestration platform