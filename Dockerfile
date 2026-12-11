# The recipe for LedgerMind's box: a small Linux computer with everything the website needs.
# Build it:  docker build -t ledgermind .
# Run it:    docker run --rm -p 127.0.0.1:8501:8501 --env-file .env ledgermind

FROM python:3.12-slim
WORKDIR /app

# The libraries first: Docker remembers this slow step until requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Our code (.dockerignore lists what stays out, above all the secret .env file)
COPY . .

# Build the bank's database and the policy search. The last command also downloads the two small AI models.
RUN python scripts/download_data.py && python scripts/build_db.py && rm -r data/raw
RUN python -m src.docs_agent.index && python -m src.docs_agent.search "What is the statement fee?"

# 0.0.0.0 = also listen to visitors from outside the box
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "streamlit_app.py", "--server.address=0.0.0.0"]