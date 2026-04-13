import os

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev-only-change-me')

# Lazy-init so the app starts even if .env isn't fully configured yet
_epic = None


def get_epic():
    global _epic
    if _epic is None:
        from epic_client import EpicClient
        _epic = EpicClient(
            client_id=os.environ['EPIC_CLIENT_ID'],
            private_key_path=os.environ['EPIC_PRIVATE_KEY_PATH'],
            fhir_base_url=os.getenv(
                'EPIC_FHIR_BASE_URL',
                'https://fhir.epic.com/interconnect-fhir-oauth/api/FHIR/R4',
            ),
            token_url=os.getenv(
                'EPIC_TOKEN_URL',
                'https://fhir.epic.com/interconnect-fhir-oauth/oauth2/token',
            ),
        )
    return _epic


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/search', methods=['POST'])
def search():
    """Receive the run sheet form, search Epic for the patient."""
    run_data = {
        # Patient search fields
        'first_name':     request.form.get('first_name', '').strip(),
        'last_name':      request.form.get('last_name', '').strip(),
        'birth_date':     request.form.get('birth_date', '').strip(),
        # Incident info
        'run_number':     request.form.get('run_number', '').strip(),
        'incident_date':  request.form.get('incident_date', '').strip(),
        'incident_time':  request.form.get('incident_time', '').strip(),
        'chief_complaint':request.form.get('chief_complaint', '').strip(),
        # Vitals
        'hr':             request.form.get('hr', '').strip(),
        'bp_systolic':    request.form.get('bp_systolic', '').strip(),
        'bp_diastolic':   request.form.get('bp_diastolic', '').strip(),
        'rr':             request.form.get('rr', '').strip(),
        'spo2':           request.form.get('spo2', '').strip(),
        'gcs':            request.form.get('gcs', '').strip(),
        'temp':           request.form.get('temp', '').strip(),
        'glucose':        request.form.get('glucose', '').strip(),
        # Interventions + meds
        'interventions':  request.form.getlist('interventions'),
        'medications':    request.form.get('medications', '').strip(),
        # Narrative + crew
        'narrative':      request.form.get('narrative', '').strip(),
        'unit':           request.form.get('unit', '').strip(),
        'crew':           request.form.get('crew', '').strip(),
    }

    if not all([run_data['first_name'], run_data['last_name'], run_data['birth_date']]):
        flash('First name, last name, and date of birth are required to search for a patient.', 'error')
        return redirect(url_for('index'))

    try:
        entries = get_epic().search_patient(
            run_data['first_name'],
            run_data['last_name'],
            run_data['birth_date'],
        )
    except KeyError as e:
        flash(f'Missing configuration: {e}. Check your .env file.', 'error')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'Error searching Epic: {e}', 'error')
        return redirect(url_for('index'))

    patients = [entry['resource'] for entry in entries if 'resource' in entry]

    # Join interventions list into a comma string for passing through hidden fields
    run_data['interventions_str'] = ','.join(run_data['interventions'])

    return render_template('results.html', patients=patients, run_data=run_data)


@app.route('/submit', methods=['POST'])
def submit():
    """Write the run sheet to Epic for the selected patient."""
    patient_id = request.form.get('patient_id', '').strip()
    if not patient_id:
        flash('No patient selected.', 'error')
        return redirect(url_for('index'))

    # Reconstruct run_data from hidden form fields
    run_data = {k: v for k, v in request.form.items() if k not in ('patient_id', 'interventions_str')}
    interventions_str = request.form.get('interventions_str', '')
    run_data['interventions'] = [i for i in interventions_str.split(',') if i]

    try:
        result = get_epic().create_document_reference(patient_id, run_data)
    except Exception as e:
        flash(f'Error writing to Epic: {e}', 'error')
        return redirect(url_for('index'))

    doc_id = result.get('id', 'unknown')
    return render_template('success.html', doc_id=doc_id, patient_id=patient_id, run_data=run_data)


if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true')
