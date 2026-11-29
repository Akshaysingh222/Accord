"""Navgarh Vidya Scholarship (NVS). Fictional; see RULEBOOK.md Part A."""
from accord.model import Effort, Field, Kind, Move, Scheme, at_least, at_most, must_be

SRC = "RULEBOOK.md#part-a-navgarh-vidya-scholarship-nvs"
FRESH = ("applicant_type", "fresh")
RENEWAL = ("applicant_type", "renewal")

FIELDS = (
    Field("applicant_type", "Application type", Kind.ENUM,
          "Is this a fresh application or a renewal?", domain=("fresh", "renewal"),
          why_fixed="Depends on whether you already hold the scholarship."),
    Field("course_mode", "Course mode", Kind.ENUM,
          "Is your course regular, distance or correspondence?",
          domain=("regular", "distance", "correspondence"), move=Move.ANY, effort=Effort.HIGH,
          how_to_change="Switch to a regular course (distance and correspondence courses are excluded)."),
    Field("institution_recognised", "Institution recognised by Navgarh Board", Kind.BOOL,
          "Is your college recognised by the Navgarh Board of Higher Education?",
          domain=(True, False), move=Move.ANY, effort=Effort.HIGH,
          how_to_change="Study at an institution recognised by the Navgarh Board of Higher Education."),
    Field("other_scholarship", "Receiving another scholarship / fee waiver", Kind.BOOL,
          "Are you receiving any other scholarship, fee waiver or fee reimbursement?",
          domain=(True, False), move=Move.ANY, effort=Effort.MEDIUM,
          how_to_change="Give up the other scholarship or fee waiver to take this one. Compare the amounts first."),
    Field("domicile_years", "Years domiciled in Navgarh", Kind.INT,
          "How many years have you lived (been domiciled) in Navgarh?",
          move=Move.UP_ONLY, effort=Effort.LOW, unit=" yrs", lo=0, hi=60,
          how_to_change="You become eligible once you have {to} of domicile in Navgarh."),
    Field("class12_pct", "Class XII marks (%)", Kind.FLOAT,
          "What percentage did you score in your Class XII board exam?",
          why_fixed="Class XII results are final.", step=0.1, unit="%", lo=0, hi=100),
    Field("family_income", "Gross annual family income", Kind.INT,
          "What is your family's gross annual income (₹)?",
          move=Move.ANY, effort=Effort.HIGH, unit="₹", step=1, lo=0, hi=5_000_000,
          how_to_change=("You are {delta_fmt} over the limit. This only changes if your family's real income "
                         "is at or below the limit and a current income certificate shows it. "
                         "Accord never suggests misreporting income.")),
    Field("income_certificate", "Income certificate", Kind.ENUM,
          "Do you have an income certificate, and was it issued in the last 12 months?",
          domain=("valid", "expired", "none"), move=Move.ANY, effort=Effort.LOW,
          how_to_change="Get a fresh income certificate from any e-Seva centre (one issued in the last 12 months)."),
    Field("last_exam_pct", "Previous annual exam (%)", Kind.FLOAT,
          "What percentage did you get in your previous annual exam?",
          why_fixed="Last year's exam result is final.", step=0.1, unit="%", lo=0, hi=100),
    Field("attendance_pct", "Attendance this year (%)", Kind.FLOAT,
          "What is your attendance this academic year (%)?",
          move=Move.UP_ONLY, effort=Effort.MEDIUM, step=0.1, unit="%", lo=0, hi=100,
          how_to_change="Raise attendance by {delta} points before renewal verification."),
)

RULES = (
    must_be("nvs.3.1", "course_mode", ["regular"], "NVS-3.1", SRC,
            "Must be pursuing a regular course."),
    must_be("nvs.3.2", "institution_recognised", [True], "NVS-3.2", SRC,
            "Institution must be recognised by the Navgarh Board of Higher Education.",
            labels={False: "your institution is not recognised"}),
    must_be("nvs.3.3", "other_scholarship", [False], "NVS-3.3", SRC,
            "Must not be receiving any other scholarship, fee waiver or reimbursement.",
            labels={True: "you already receive another scholarship or fee waiver"}),
    at_least("nvs.3.4", "domicile_years", 3, "NVS-3.4", SRC,
             "Domiciled in Navgarh for at least 3 years.", unit=" yrs"),
    at_least("nvs.4.1", "class12_pct", 75, "NVS-4.1", SRC,
             "Fresh applicants: at least 75% in Class XII.", applies_if=FRESH, unit="%"),
    at_most("nvs.4.2", "family_income", 300_000, "NVS-4.2", SRC,
            "Fresh applicants: family income not above ₹3,00,000 per year.", applies_if=FRESH),
    must_be("nvs.4.3", "income_certificate", ["valid"], "NVS-4.3", SRC,
            "Fresh applicants: income certificate issued within the last 12 months.", applies_if=FRESH,
            labels={"expired": "your income certificate is older than 12 months",
                    "none": "you don't have an income certificate"}),
    at_least("nvs.5.1", "last_exam_pct", 50, "NVS-5.1", SRC,
             "Renewal: at least 50% in the previous annual exam.", applies_if=RENEWAL, unit="%"),
    at_least("nvs.5.2", "attendance_pct", 75, "NVS-5.2", SRC,
             "Renewal: attendance at least 75%.", applies_if=RENEWAL, unit="%"),
)

SCHEME = Scheme(
    id="nvs",
    name="Navgarh Vidya Scholarship (NVS)",
    summary="₹15,000 per year for undergraduate students. Department of Higher Education, Navgarh.",
    fields=FIELDS,
    rules=RULES,
)
