# Group-Match

## Setup

1. Install Python and MongoDB, or create a MongoDB Atlas cluster.
2. Clone this repository and open its folder:

```bash
git clone https://github.com/Rafael-Lozoya-III/CS-senior-project.git
cd CS-senior-project
```

3. Create and activate a virtual environment.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

4. Install the packages:

```bash
pip install -r requirements.txt
```

5. Create a `.env` file in this folder. Add your MongoDB connection URI:

```dotenv
MONGODB_URI=mongodb+srv://<username>:<password>@<cluster-host>/?retryWrites=true&w=majority
```

For local MongoDB, use its `mongodb://` connection URI instead. Do not share or commit your `.env` file.

6. Set up the database and start the app:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

7. Open <http://127.0.0.1:8000/>.

## Team

Rafael Lozoya, Alfredo Zavala, Jordan Gutierrez
