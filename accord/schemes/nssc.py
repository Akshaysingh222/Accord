"""Navgarh Shramik Suraksha Card (NSSC). Fictional; see RULEBOOK.md Part B."""
from accord.model import Effort, Field, Kind, Move, Scheme, at_least, at_most, between, must_be

SRC = "RULEBOOK.md#part-b-navgarh-shramik-suraksha-card-nssc"

FIELDS = (
    Field("is_resident", "Resident of Navgarh", Kind.BOOL, "Do you live in Navgarh?",
          domain=(True, False), why_fixed="Accord does not advise relocating to qualify for a scheme."),
    Field("age", "Age (years)", Kind.INT, "How old are you (completed years)?",
          move=Move.UP_ONLY, effort=Effort.LOW, unit=" yrs", lo=0, hi=100,
          why_fixed="Age only goes up.",
          how_to_change="You can apply once you turn {to} (in {delta} year(s))."),
    Field("workdays_12m", "Registered workdays (last 12 months)", Kind.INT,
          "How many days of registered work do you have with the Navgarh Labour Registry in the last 12 months?",
          move=Move.UP_ONLY, effort=Effort.MEDIUM, unit=" days", lo=0, hi=366,
          how_to_change="Log {delta} more day(s) of registered work. Ask your employer or contractor to record them with the Labour Registry."),
    Field("monthly_income", "Monthly income", Kind.INT, "What is your monthly income (₹)?",
          move=Move.ANY, effort=Effort.HIGH, unit="₹", lo=0, hi=1_000_000,
          how_to_change="You are {delta_fmt} over the limit. This only changes if your real income falls. Accord never suggests misreporting income."),
    Field("has_bank_account", "Bank account in own name", Kind.BOOL,
          "Do you have a bank account in your own name?", domain=(True, False),
          move=Move.ANY, effort=Effort.LOW,
          how_to_change="Open a zero-balance bank account in your own name (any bank or the Navgarh Gramin Bank)."),
    Field("govt_employee", "Government employee", Kind.BOOL, "Are you a government employee?",
          domain=(True, False),
          why_fixed="Accord will not suggest leaving a job to qualify for a scheme."),
)

RULES = (
    must_be("nssc.2.1", "is_resident", [True], "NSSC-2.1", SRC, "Must be a resident of Navgarh.",
            labels={False: "you are not a resident of Navgarh"}),
    between("nssc.2.2", "age", 18, 60, "NSSC-2.2", SRC, "Age 18 to 60 (inclusive).", unit=" yrs"),
    at_least("nssc.2.3", "workdays_12m", 90, "NSSC-2.3", SRC,
             "At least 90 days of registered work in the last 12 months.", unit=" days"),
    at_most("nssc.2.4", "monthly_income", 25_000, "NSSC-2.4", SRC,
            "Monthly income not above ₹25,000."),
    must_be("nssc.2.5", "has_bank_account", [True], "NSSC-2.5", SRC,
            "Must have a bank account in own name.",
            labels={False: "you don't have a bank account in your own name"}),
    must_be("nssc.2.6", "govt_employee", [False], "NSSC-2.6", SRC,
            "Must not be a government employee.",
            labels={True: "government employees are not eligible"}),
)

SCHEME = Scheme(
    id="nssc",
    name="Navgarh Shramik Suraksha Card (NSSC)",
    summary="Accident cover of ₹2,00,000, plus ₹1,000 per month during declared work stoppages. Department of Labour, Navgarh.",
    fields=FIELDS,
    rules=RULES,
)
