"""
Epic FHIR client — handles Backend Services JWT auth and FHIR operations.
"""

import base64
import time
import uuid
from datetime import datetime, timezone

import jwt
import requests


class EpicClient:
    def __init__(self, client_id, private_key_path, fhir_base_url, token_url):
        self.client_id = client_id
        self.fhir_base_url = fhir_base_url.rstrip('/')
        self.token_url = token_url

        with open(private_key_path, 'rb') as f:
            self.private_key = f.read()

        self._access_token = None
        self._token_expiry = 0

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def _get_access_token(self):
        """Return a valid Bearer token, refreshing if expired."""
        if self._access_token and time.time() < self._token_expiry - 30:
            return self._access_token

        now = int(time.time())
        payload = {
            'iss': self.client_id,
            'sub': self.client_id,
            'aud': self.token_url,
            'jti': str(uuid.uuid4()),
            'iat': now,
            'exp': now + 300,  # 5 minutes max per Epic spec
        }

        signed_jwt = jwt.encode(payload, self.private_key, algorithm='RS384')

        resp = requests.post(self.token_url, data={
            'grant_type': 'client_credentials',
            'client_assertion_type': 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer',
            'client_assertion': signed_jwt,
        })
        resp.raise_for_status()

        token_data = resp.json()
        self._access_token = token_data['access_token']
        self._token_expiry = now + token_data.get('expires_in', 3600)
        return self._access_token

    def _headers(self):
        return {
            'Authorization': f'Bearer {self._get_access_token()}',
            'Content-Type': 'application/fhir+json',
            'Accept': 'application/fhir+json',
        }

    # ------------------------------------------------------------------
    # FHIR operations
    # ------------------------------------------------------------------

    def search_patient(self, first_name, last_name, birth_date):
        """
        Search Epic for a patient by name and date of birth.
        birth_date: string in YYYY-MM-DD format.
        Returns a list of FHIR Bundle entry dicts.
        """
        resp = requests.get(
            f'{self.fhir_base_url}/Patient',
            params={
                'given': first_name,
                'family': last_name,
                'birthdate': birth_date,
            },
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json().get('entry', [])

    def create_document_reference(self, patient_id, run_data):
        """
        Post an EMS run sheet to Epic as a DocumentReference.
        Returns the created resource dict.
        """
        text = _format_run_sheet(run_data)
        encoded = base64.b64encode(text.encode('utf-8')).decode('ascii')
        now = datetime.now(timezone.utc).isoformat()
        run_number = run_data.get('run_number', 'Unknown')

        doc_ref = {
            'resourceType': 'DocumentReference',
            'status': 'current',
            'type': {
                'coding': [{
                    'system': 'http://loinc.org',
                    'code': '67796-3',
                    'display': 'EMS patient care report - basic',
                }]
            },
            'subject': {'reference': f'Patient/{patient_id}'},
            'date': now,
            'author': [{'display': f"EMS Unit {run_data.get('unit', '')} — Run #{run_number}"}],
            'description': f'EMS Run Sheet #{run_number}',
            'content': [{
                'attachment': {
                    'contentType': 'text/plain',
                    'data': encoded,
                    'title': f'EMS Run Sheet #{run_number}',
                    'creation': now,
                }
            }],
            'context': {
                'event': [{
                    'coding': [{
                        'system': 'http://snomed.info/sct',
                        'code': '409971007',
                        'display': 'Emergency medical services',
                    }]
                }]
            },
        }

        resp = requests.post(
            f'{self.fhir_base_url}/DocumentReference',
            json=doc_ref,
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.json()


# ------------------------------------------------------------------
# Run sheet text formatter
# ------------------------------------------------------------------

def _format_run_sheet(d):
    """Format run sheet form data as a readable plain-text document."""
    interventions = d.get('interventions') or []
    if isinstance(interventions, str):
        interventions = [i for i in interventions.split(',') if i]

    all_interventions = [
        'o2_therapy',
        'iv_io_access',
        'cardiac_monitor',
        'ecg_12lead',
        'cpr',
        'airway_management',
        'spinal_immobilization',
        'hemorrhage_control',
    ]
    intervention_labels = {
        'o2_therapy':           'O2 therapy',
        'iv_io_access':         'IV/IO access',
        'cardiac_monitor':      'Cardiac monitoring',
        'ecg_12lead':           '12-lead ECG',
        'cpr':                  'CPR / Resuscitation',
        'airway_management':    'Airway management',
        'spinal_immobilization':'Spinal immobilization',
        'hemorrhage_control':   'Hemorrhage control / tourniquet',
    }

    def check(key):
        return '[x]' if key in interventions else '[ ]'

    lines = [
        '=' * 52,
        'EMS PATIENT CARE REPORT',
        '=' * 52,
        f"Run Number:      {d.get('run_number', '')}",
        f"Date:            {d.get('incident_date', '')}",
        f"Time:            {d.get('incident_time', '')}",
        f"Unit:            {d.get('unit', '')}",
        f"Crew:            {d.get('crew', '')}",
        '',
        'PATIENT INFORMATION',
        '-' * 28,
        f"Name:            {d.get('first_name', '')} {d.get('last_name', '')}",
        f"Date of Birth:   {d.get('birth_date', '')}",
        '',
        'INCIDENT INFORMATION',
        '-' * 28,
        f"Chief Complaint: {d.get('chief_complaint', '')}",
        '',
        'INITIAL VITAL SIGNS',
        '-' * 28,
        f"Heart Rate:      {d.get('hr', '')} bpm",
        f"Blood Pressure:  {d.get('bp_systolic', '')}/{d.get('bp_diastolic', '')} mmHg",
        f"Resp Rate:       {d.get('rr', '')} /min",
        f"SpO2:            {d.get('spo2', '')}%",
        f"GCS:             {d.get('gcs', '')}",
        f"Temperature:     {d.get('temp', '')} F",
        f"Blood Glucose:   {d.get('glucose', '')} mg/dL",
        '',
        'INTERVENTIONS',
        '-' * 28,
    ]

    for key in all_interventions:
        lines.append(f"{check(key)} {intervention_labels[key]}")

    meds = d.get('medications', '').strip()
    lines += [
        '',
        'MEDICATIONS ADMINISTERED',
        '-' * 28,
        meds if meds else '(none)',
        '',
        'NARRATIVE',
        '-' * 28,
        d.get('narrative', '').strip() or '(none)',
        '',
        '=' * 52,
        'Generated by EMS-Epic Integration (prototype)',
        '=' * 52,
    ]

    return '\n'.join(lines)
