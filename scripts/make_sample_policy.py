"""Creates a FICTIONAL sample policy so you can try the app without private documents."""
from pathlib import Path

import pymupdf

PAGES = [
    """SAMPLE HEALTH SHIELD POLICY (FICTIONAL, FOR TESTING ONLY)
1. Coverage
Hospitalisation expenses are covered when the insured is admitted for at least 24 hours.
Day care procedures such as cataract surgery, dialysis and chemotherapy are covered without 24 hour admission.
Room rent is limited to 1 percent of the sum insured per day.
Ambulance charges are covered up to Rs 2000 per hospitalisation.
2. Cataract limit
The maximum payable for cataract surgery is Rs 40000 per eye.""",
    """3. Waiting periods
There is an initial waiting period of 30 days for any illness, except accidents.
Cataract surgery and hernia repair have a waiting period of 24 months from the policy start date.
Pre-existing diseases such as diabetes and hypertension have a waiting period of 36 months.
Maternity expenses have a waiting period of 48 months.""",
    """4. Exclusions
Cosmetic surgery is not covered unless required after an accident.
Dental treatment is not covered unless caused by an accident.
Spectacles, contact lenses and hearing aids are not covered.
Injuries from hazardous sports are excluded.""",
    """5. Claims
The insurer must be informed within 48 hours of an emergency admission.
All reimbursement claims must be submitted within 30 days of discharge.
Required documents for a claim: claim form, discharge summary, original bills, payment receipts, doctor prescription, diagnostic reports, identity proof.
6. Renewal
A grace period of 30 days is allowed for renewal.""",
]


def build(path: Path) -> Path:
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 60, 545, 780), text, fontsize=11.5, lineheight=1.6)
    doc.save(path)
    return path


if __name__ == "__main__":
    print("Created", build(Path(__file__).resolve().parent.parent / "sample_policy.pdf"))
