# EMS → Epic Integration (Testing Prototype)

A Flask web app that lets a paramedic enter an EMS run sheet and post it to an Epic patient chart as a `DocumentReference` via the Epic FHIR R4 API.

## What It Does

1. Medic fills out a web form with patient info, vitals, interventions, and narrative
2. App searches Epic for a matching patient by name + date of birth
3. Medic selects the correct patient match
4. App writes the run sheet to Epic as a `DocumentReference` (LOINC 67796-3: EMS patient care report)

---

## Setup

### 1. Register an Epic developer account

Go to https://open.epic.com and create a free account.

### 2. Create a Backend Services app

1. In the developer portal, click **Create App**
2. Choose **Backend Services** (system-to-system, no user login)
3. Set the application name (e.g., "EMS Run Sheet Test")
4. Under **FHIR Version**, select **R4**
5. Under **Required Scopes**, add:
   - `system/Patient.read`
   - `system/DocumentReference.write`
6. Save the app — note your **Client ID**

### 3. Generate an RSA key pair

```bash
cd testing/ems-epic-integration
python generate_keys.py
```

This creates `private_key.pem` (keep secret, gitignored) and prints the public JWK to paste into the Epic developer portal.

In the portal, go to your app → **Public Keys** → **Add Public Key** → paste the JWK JSON output.

### 4. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:
- `EPIC_CLIENT_ID` — from the developer portal
- `EPIC_PRIVATE_KEY_PATH` — path to your `private_key.pem`

### 5. Install dependencies and run

```bash
pip install -r requirements.txt
flask run
```

Open http://localhost:5000

---

## Test Patients

Epic's sandbox has pre-loaded test patients. A few you can use:

| Name | DOB |
|------|-----|
| Camila Lopez | 1987-08-18 |
| Derrick Lin | 1974-01-01 |
| Jason Argonaut | 1985-08-01 |

Search by name + DOB on the form. If no match is found, the sandbox may require exact spelling — check https://open.epic.com/MyApps/Sandbox for the full patient list.

---

## File Structure

```
ems-epic-integration/
├── app.py              ← Flask routes
├── epic_client.py      ← Epic auth + FHIR API calls
├── generate_keys.py    ← One-time RSA key pair setup
├── requirements.txt
├── .env.example
└── templates/
    ├── layout.html
    ├── index.html      ← Run sheet form
    ├── results.html    ← Patient match + confirm
    └── success.html    ← Confirmation
```

---

## Next Steps (beyond this prototype)

- Integrate with an ePCR API (ImageTrend, ESO, Zoll, etc.) to pull run data automatically
- Trigger on patient registration event in Epic (via subscription or EHR launch)
- Register the app against your institution's Epic instance (requires IS team)
- Add Encounter context to link the document to the specific ED visit
