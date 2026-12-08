"""
Salary Tax Comparator v2: AT, HU, PL, FR + Geneva resident + Frontalier.
2026 tax rules, simplified for comparison. Live FX from yfinance.
"""

from datetime import datetime

import streamlit as st
import plotly.graph_objects as go

# ── Fallback exchange rates (used if yfinance fails) ──────────────────────
EUR_HUF_FALLBACK = 400.0
EUR_PLN_FALLBACK = 4.20
EUR_CHF_FALLBACK = 0.95

# Mutable globals (overridden after sidebar resolves)
EUR_HUF = EUR_HUF_FALLBACK
EUR_PLN = EUR_PLN_FALLBACK
EUR_CHF = EUR_CHF_FALLBACK


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_fx_rates() -> dict:
    """Fetch latest EUR-cross rates from yfinance. Cached for 1 hour."""
    out = {
        "EUR_HUF": (EUR_HUF_FALLBACK, "fallback", None),
        "EUR_PLN": (EUR_PLN_FALLBACK, "fallback", None),
        "EUR_CHF": (EUR_CHF_FALLBACK, "fallback", None),
    }
    try:
        import yfinance as yf
        for key, ticker in [
            ("EUR_HUF", "EURHUF=X"),
            ("EUR_PLN", "EURPLN=X"),
            ("EUR_CHF", "EURCHF=X"),
        ]:
            try:
                hist = yf.Ticker(ticker).history(period="5d")
                if len(hist) > 0:
                    last = float(hist["Close"].iloc[-1])
                    last_date = hist.index[-1].date().isoformat()
                    out[key] = (last, "yfinance", last_date)
            except Exception:
                pass
    except Exception:
        pass
    return out

COLORS = {
    "France": "#002395",
    "Austria": "#ED2939",
    "Hungary": "#477050",
    "Poland": "#DC143C",
    "Geneva (resident)": "#D52B1E",
    "Frontalier (FR/GE)": "#0055A4",
}

# ════════════════════════════════════════════════════════════════════════════
#  HELPERS, Switzerland
# ════════════════════════════════════════════════════════════════════════════

def lpp_rate_total(age: int) -> float:
    """Total LPP contribution rate (employee + employer) by age."""
    if age < 25:
        return 0.0
    if age < 35:
        return 0.07
    if age < 45:
        return 0.10
    if age < 55:
        return 0.15
    return 0.18


def lpp_coordinated(gross_chf: float) -> float:
    """LPP coordinated salary 2026 (OFAS): none below the 22,680 entry threshold,
    otherwise min(gross, 90,720) - 26,460, at least 3,780."""
    if gross_chf < 22_680:
        return 0.0
    return max(min(gross_chf, 90_720) - 26_460, 3_780)


def swiss_social_employee(gross_chf: float, age: int) -> tuple[float, dict]:
    """Returns (total_chf, parts_dict) for the employee side, 2026."""
    avs = gross_chf * 0.0530  # AVS/AI/APG, no cap
    ac = min(gross_chf, 148_200) * 0.011   # the 0.5% solidarity rate above 148,200 ended in 2023
    aanp = min(gross_chf, 148_200) * 0.0120   # varies by insurer
    amat = gross_chf * 0.00029   # Geneva maternity insurance 2026, employee half of 0.058%
    coord = lpp_coordinated(gross_chf)
    lpp = coord * (lpp_rate_total(age) / 2)  # 50/50 split
    total = avs + ac + aanp + amat + lpp
    return total, {
        "AVS/AI/APG (5.30%)": avs,
        "AC (1.1% to 148,200)": ac,
        "AANP non-occupational accident (1.20%)": aanp,
        "AMat Geneva (0.029%)": amat,
        f"LPP 2nd pillar ({lpp_rate_total(age)*100:.0f}% age {age}, half employee)": lpp,
    }


def swiss_social_employer(gross_chf: float, age: int) -> tuple[float, dict]:
    """Returns (total_chf, parts_dict) for the employer side, Geneva 2026."""
    avs = gross_chf * 0.0530
    ac = min(gross_chf, 148_200) * 0.011
    aap = min(gross_chf, 148_200) * 0.005  # occupational accident, employer pays (varies)
    amat = gross_chf * 0.00029
    af = gross_chf * 0.0235  # family allowances 2.22% (cantonal fund) + childcare 0.07% + training ~0.06%
    coord = lpp_coordinated(gross_chf)
    lpp = coord * (lpp_rate_total(age) / 2)
    admin = gross_chf * 0.003  # caisse de pension admin
    total = avs + ac + aap + amat + af + lpp + admin
    return total, {
        "AVS/AI/APG (5.30%)": avs,
        "AC (1.1% to 148,200)": ac,
        "AAP occupational accident (~0.5%)": aap,
        "AMat (0.029%)": amat,
        "Family allowances, childcare and training funds (~2.35%)": af,
        "LPP employer half": lpp,
        "Frais admin caisse (~0.3%)": admin,
    }


def ifd_federal(taxable_chf: float, married: bool, num_children: int) -> float:
    """Federal direct tax 2026 (AFC/ESTV tariff 2026), minus 263 CHF per child."""
    if taxable_chf <= 0:
        return 0.0

    if married:
        if taxable_chf >= 941_400:
            return max(taxable_chf * 0.115 - num_children * 263, 0)
        brackets = [
            (29_700, 0.00), (53_400, 0.01), (61_300, 0.02), (79_100, 0.03), (94_900, 0.04),
            (108_700, 0.05), (120_600, 0.06), (130_500, 0.07), (138_400, 0.08), (144_300, 0.09),
            (148_300, 0.10), (150_400, 0.11), (152_400, 0.12), (941_400, 0.13),
        ]
    else:
        if taxable_chf >= 794_000:
            return max(taxable_chf * 0.115 - num_children * 263, 0)
        brackets = [
            (15_200, 0.00), (33_200, 0.0077), (43_500, 0.0088), (58_000, 0.0264),
            (76_200, 0.0297), (82_100, 0.0594), (108_900, 0.066), (141_500, 0.088),
            (185_100, 0.11), (794_000, 0.132),
        ]

    tax = 0.0
    prev = 0
    for upper, rate in brackets:
        if taxable_chf <= prev:
            break
        chunk = min(taxable_chf, upper) - prev
        tax += chunk * rate
        prev = upper
    return max(tax - num_children * 263, 0)


# Geneva base tariff 2026 (LIPP art. 41, indexed): upper edge of each band, marginal rate
ICC_BRACKETS_2026 = [
    (18_700, 0.0), (22_530, 0.073), (24_784, 0.082), (27_036, 0.091), (29_290, 0.10),
    (34_922, 0.109), (39_428, 0.113), (43_935, 0.123), (48_441, 0.128), (77_730, 0.132),
    (127_297, 0.142), (171_231, 0.15), (193_762, 0.156), (277_125, 0.158), (295_150, 0.16),
    (415_688, 0.168), (651_131, 0.176), (float("inf"), 0.18),
]


def icc_geneva(taxable_chf: float, splitting: bool, communal_pct: float = 45.49) -> float:
    """Geneva cantonal + communal income tax 2026.
    Base tax B from the tariff; married couples and single parents living with a dependant
    get full splitting (2 x tax on half the income).
    Cantonal: B x 1.475 x 0.88 (47.5% centimes, 12% cut) + 1% home-care centime;
    communal: B x the commune's centimes (City of Geneva 45.49)."""
    if taxable_chf <= 0:
        return 0.0

    def base(income: float) -> float:
        b, prev = 0.0, 0.0
        for upper, rate in ICC_BRACKETS_2026:
            if income <= prev:
                break
            b += (min(income, upper) - prev) * rate
            prev = upper
        return b

    b = 2 * base(taxable_chf / 2) if splitting else base(taxable_chf)
    return b * (1.475 * 0.88 + 0.01 + communal_pct / 100)


# ════════════════════════════════════════════════════════════════════════════
#  CALCULATORS
# ════════════════════════════════════════════════════════════════════════════

def calc_france(gross_eur: float, married: bool, child_ages: list[int], age: int) -> dict:
    """France 2026: barème of the 2026 finance law (loi n° 2026-103, applied in 2026),
    ~22.5% employee social charges, quotient familial with its cap, décote, CAF benefits."""
    gross = gross_eur
    children = len(child_ages)

    social_rate = 0.225
    social = gross * social_rate

    employer_rate = 0.43
    employer_cost = gross * employer_rate
    total_cost = gross + employer_cost

    # Non-deductible CSG 2.4% + CRDS 0.5%, on 98.25% of gross up to 4x PASS (192,240), 100% above
    csg_base = min(gross, 192_240) * 0.9825 + max(gross - 192_240, 0)
    non_deductible = csg_base * 0.029
    deductible_charges = social - non_deductible
    net_imposable = gross - deductible_charges

    # 10% professional expenses: min 509, max 14,555 (2026, impots.gouv aide-mémoire)
    deduction_10 = min(max(net_imposable * 0.10, 509), 14_555)
    revenu_fiscal = max(net_imposable - deduction_10, 0)

    single_parent = (not married) and children >= 1
    parts = 1.0
    if married:
        parts = 2.0
    if children >= 1:
        parts += 0.5
    if children >= 2:
        parts += 0.5
    if children >= 3:
        parts += (children - 2) * 1.0
    if single_parent:
        parts += 0.5

    # Barème 2026 finance law (service-public A18045)
    brackets = [
        (11_600, 0.00),
        (29_579 - 11_600, 0.11),
        (84_577 - 29_579, 0.30),
        (181_917 - 84_577, 0.41),
        (float("inf"), 0.45),
    ]

    def tax_for(income: float, n_parts: float) -> float:
        per_part = income / n_parts
        t, remaining = 0.0, per_part
        for width, rate in brackets:
            chunk = min(remaining, width)
            t += chunk * rate
            remaining -= chunk
            if remaining <= 0:
                break
        return t * n_parts

    raw_tax = tax_for(revenu_fiscal, parts)

    # Quotient familial cap: 1,807 per extra half-part; a single parent's first child 4,262
    base_parts = 2.0 if married else 1.0
    extra_half_parts = (parts - base_parts) / 0.5
    if extra_half_parts > 0:
        tax_no_kids = tax_for(revenu_fiscal, base_parts)
        if single_parent:
            max_advantage = 4_262 + max(extra_half_parts - 2, 0) * 1_807
        else:
            max_advantage = extra_half_parts * 1_807
        if tax_no_kids - raw_tax > max_advantage:
            raw_tax = tax_no_kids - max_advantage

    # Décote: 897 single / 1,483 couple minus 45.25% of the tax, below 1,982 / 3,277
    decote = 0.0
    if married and raw_tax < 3_277:
        decote = max(1_483 - 0.4525 * raw_tax, 0)
    elif not married and raw_tax < 1_982:
        decote = max(897 - 0.4525 * raw_tax, 0)
    income_tax = max(raw_tax - decote, 0)

    # Allocations familiales from 1 April 2026 (caf.fr), modulated by income.
    # Age supplement: children born before 1 March 2012 from 14, later ones from 18,
    # so in 2026 it applies from age 15 in practice. Paid until 20.
    af_kids = [a for a in child_ages if a < 20]
    family_allowance = 0.0
    if len(af_kids) >= 2:
        extra = len(af_kids) - 2
        full_limit = 79_980 + extra * 6_664
        half_limit = 106_604 + extra * 6_664
        factor = 1.0 if revenu_fiscal <= full_limit else 0.5 if revenu_fiscal <= half_limit else 0.25
        monthly = 152.25 + extra * 195.07 + sum(1 for a in af_kids if a >= 15) * 76.13
        family_allowance = monthly * factor * 12

    # Allocation de rentrée scolaire 2026, under an income ceiling (28,956 + 6,682 per extra child)
    ars = 0.0
    ars_ceiling = 28_956 + max(len(af_kids) - 1, 0) * 6_682
    if revenu_fiscal <= ars_ceiling:
        for ca in child_ages:
            if 6 <= ca <= 10:
                ars += 426.87
            elif 11 <= ca <= 14:
                ars += 450.41
            elif 15 <= ca <= 18:
                ars += 466.02
    family_allowance += ars

    net = gross - social - income_tax
    net_with_allowances = net + family_allowance

    return {
        "country": "France",
        "label": "France",
        "flag": "\U0001F1EB\U0001F1F7",
        "currency": "EUR",
        "gross_local": gross, "gross_eur": gross,
        "employer_cost_eur": employer_cost, "total_cost_eur": total_cost,
        "employer_rate": employer_rate,
        "social_security_eur": social,
        "income_tax_eur": income_tax,
        "family_credits_eur": family_allowance,
        "net_eur": net,
        "net_with_benefits_eur": net_with_allowances,
        "effective_rate": (social + income_tax) / gross * 100 if gross else 0,
        "monthly_net_eur": net / 12,
        "breakdown": {
            "Gross salary": f"€{gross:,.0f}",
            "Employee social (22.5%)": f"-€{social:,.0f}",
            "10% professional deduction": f"-€{deduction_10:,.0f}",
            f"Taxable income ({parts:.1f} parts)": f"€{revenu_fiscal:,.0f}",
            "Décote": f"-€{decote:,.0f}" if decote else "N/A",
            "Income tax": f"-€{income_tax:,.0f}",
            "Alloc. familiales + ARS": f"+€{family_allowance:,.0f}" if family_allowance else "N/A",
            "_div1": "_",
            "Net salary": f"€{net:,.0f}",
            "Net + benefits": f"€{net_with_allowances:,.0f}",
            "_section_employer": "Employer side",
            "Employer charges (43%)": f"+€{employer_cost:,.0f}",
            "Total cost to employer": f"€{total_cost:,.0f}",
        },
    }


def calc_austria(gross_eur: float, married: bool, child_ages: list[int], age: int) -> dict:
    """Austria 2026: 14 salaries, SV capped per month and on the 13th/14th separately,
    progressive tariff, Sonderzahlungen bands, Verkehrs-, Familienbonus and AVAB/AEAB credits."""
    gross = gross_eur
    children = len(child_ages)
    monthly_gross = gross / 14

    # Social insurance 2026 (WKO): 18.07% on monthly pay, 17.07% on the 13th/14th,
    # unemployment share reduced for low pay; cap 6,930 a month and 13,860 for the two extras
    alv_relief = 0.03 if monthly_gross <= 2_225 else 0.02 if monthly_gross <= 2_427 else 0.01 if monthly_gross <= 2_630 else 0.0
    reg_rate = 0.1807 - alv_relief
    sz_rate = 0.1707 - alv_relief
    reg_base_m = min(monthly_gross, 6_930)
    sz_base = min(2 * monthly_gross, 13_860)
    social_reg = reg_base_m * 12 * reg_rate
    social_sz = sz_base * sz_rate
    social = social_reg + social_sz

    # Employer: SI 20.98% (20.48% on extras) under the same caps, plus MV 1.53, DB 3.70,
    # DZ ~0.36 (Vienna) and Kommunalsteuer 3.00 on all pay
    employer_cost = reg_base_m * 12 * 0.2098 + sz_base * 0.2048 + gross * 0.0859
    employer_rate = employer_cost / gross if gross else 0
    total_cost = gross + employer_cost

    # Tariff 2026 (BMF): +1.733% indexation
    brackets = [
        (13_539, 0.00),
        (21_992 - 13_539, 0.20),
        (36_458 - 21_992, 0.30),
        (70_365 - 36_458, 0.40),
        (104_859 - 70_365, 0.48),
        (1_000_000 - 104_859, 0.50),
        (float("inf"), 0.55),
    ]
    regular_taxable = monthly_gross * 12 - social_reg
    remaining = max(regular_taxable, 0)
    regular_tax = 0.0
    for width, rate in brackets:
        chunk = min(remaining, width)
        regular_tax += chunk * rate
        remaining -= chunk
        if remaining <= 0:
            break
    verkehr = 496   # Verkehrsabsetzbetrag, every employee (low-income top-up not modelled)
    regular_tax = max(regular_tax - verkehr, 0)

    # 13th/14th (§ 67 EStG): no tax if at most 2,615; else 0% on 620, 6% to 25,000,
    # 27% to 50,000, 35.75% to 83,333 (after their own SV)
    sz_taxable = 2 * monthly_gross - social_sz
    bonus_tax = 0.0
    if 2 * monthly_gross > 2_615:
        for lo, hi, rate in [(620, 25_000, 0.06), (25_000, 50_000, 0.27), (50_000, 83_333, 0.3575), (83_333, float("inf"), 0.50)]:
            if sz_taxable > lo:
                bonus_tax += (min(sz_taxable, hi) - lo) * rate

    income_tax = regular_tax + bonus_tax

    # Familienbonus Plus 2026: 2,000.16 per child under 18, 700.08 from 18 (Familienbeihilfe kids)
    fb_kids = [a for a in child_ages if a <= 24]
    family_bonus = sum(2_000.16 if a < 18 else 700.08 for a in fb_kids)
    # AVAB (sole earner, partner income under 7,411) or AEAB (single parent): 612 / 828 / +273
    av_credit = 0.0
    if fb_kids:
        av_credit = 612 if len(fb_kids) == 1 else 828 + (len(fb_kids) - 2) * 273
    tax_before_family = income_tax
    income_tax = max(income_tax - family_bonus - av_credit, 0)
    family_tax_saving = tax_before_family - income_tax

    # Familienbeihilfe 2026 (frozen at 2025), sibling top-up, Kinderabsetzbetrag 70.90/month
    familienbeihilfe = 0.0
    for ca in fb_kids:
        if ca <= 2:
            familienbeihilfe += 138.40 * 12
        elif ca <= 9:
            familienbeihilfe += 148.00 * 12
        elif ca <= 18:
            familienbeihilfe += 171.80 * 12
        else:
            familienbeihilfe += 200.40 * 12
    sibling = {2: 8.60, 3: 21.10, 4: 32.10, 5: 38.90, 6: 43.40}.get(len(fb_kids), 63.10 if len(fb_kids) >= 7 else 0.0)
    familienbeihilfe += len(fb_kids) * sibling * 12
    kinderabsetzbetrag = len(fb_kids) * 70.90 * 12
    benefits = familienbeihilfe + kinderabsetzbetrag

    net = gross - social - income_tax
    net_with_benefits = net + benefits

    return {
        "country": "Austria",
        "label": "Austria",
        "flag": "\U0001F1E6\U0001F1F9",
        "currency": "EUR",
        "gross_local": gross, "gross_eur": gross,
        "employer_cost_eur": employer_cost, "total_cost_eur": total_cost,
        "employer_rate": employer_rate,
        "social_security_eur": social,
        "income_tax_eur": income_tax,
        "family_credits_eur": benefits + family_tax_saving,
        "net_eur": net,
        "net_with_benefits_eur": net_with_benefits,
        "effective_rate": (social + income_tax) / gross * 100 if gross else 0,
        "monthly_net_eur": net / 12,
        "breakdown": {
            "Gross salary (14 months)": f"€{gross:,.0f}",
            f"Employee SS ({reg_rate*100:.2f}%, capped)": f"-€{social:,.0f}",
            "Regular salary tax (after Verkehrsabsetzbetrag)": f"-€{regular_tax:,.0f}",
            "13th/14th month tax": f"-€{bonus_tax:,.0f}",
            f"Familienbonus + AVAB/AEAB ({len(fb_kids)} child.)": f"-€{family_tax_saving:,.0f}" if family_tax_saving else "N/A",
            "Income tax (final)": f"-€{income_tax:,.0f}",
            "Familienbeihilfe + Kinderabsetzbetrag": f"+€{benefits:,.0f}" if benefits else "N/A",
            "_div1": "_",
            "Net salary": f"€{net:,.0f}",
            "Net + benefits": f"€{net_with_benefits:,.0f}",
            "_section_employer": "Employer side",
            f"Employer charges ({employer_rate*100:.1f}%)": f"+€{employer_cost:,.0f}",
            "Total cost to employer": f"€{total_cost:,.0f}",
        },
    }


def calc_hungary(gross_eur: float, married: bool, child_ages: list[int], age: int,
                 mother: bool = False) -> dict:
    """Hungary 2026: 15% SZJA + 18.5% TB, doubled family allowance, under-25 and mothers' exemptions."""
    gross_huf = gross_eur * EUR_HUF
    children = len(child_ages)

    ss_rate = 0.185
    social = gross_huf * ss_rate

    employer_rate = 0.13
    employer_cost_huf = gross_huf * employer_rate
    employer_cost_eur = employer_cost_huf / EUR_HUF
    total_cost_eur = gross_eur + employer_cost_eur

    szja_rate = 0.15

    # Családi kedvezmény 2026, monthly tax base per child (Szja tv. 29/A): 1 / 2 / 3+ children
    dependents = sum(1 for ca in child_ages if ca < 25)
    per_child = {0: 0, 1: 133_340, 2: 266_660}.get(dependents, 440_000)
    annual_deduction = per_child * dependents * 12

    # Mothers' SZJA exemptions 2026 (NAV): 3+ children; 2 children and turning 40 or later
    # after 2025 (age 40 or less in 2026); under 30 with a child. TB stays due.
    mother_exempt = mother and (dependents >= 3 or (dependents == 2 and age <= 40) or (dependents >= 1 and age < 30))
    under25_saving = 0.0
    if mother_exempt:
        szja_due = 0.0
    else:
        taxable = gross_huf
        if age < 25:
            exempt_base = min(gross_huf, 8_589_180)   # 2026 cap, follows the average wage
            under25_saving = exempt_base * szja_rate
            taxable -= exempt_base
        szja_due = taxable * szja_rate

    # The family allowance first reduces SZJA; 15% of what is left comes off TB
    family_szja_saving = min(annual_deduction * szja_rate, szja_due)
    remaining_deduction = annual_deduction - family_szja_saving / szja_rate
    family_tb_saving = min(max(remaining_deduction, 0) * 0.15, social)

    income_tax = szja_due - family_szja_saving
    social_final = social - family_tb_saving

    total_family_credit = family_szja_saving + family_tb_saving
    net_huf = gross_huf - social_final - income_tax
    net_eur = net_huf / EUR_HUF

    # Családi pótlék 2026 (unchanged); single parents get the higher rates
    eligible_kids = [ca for ca in child_ages if ca < 20]
    n_eligible = len(eligible_kids)
    single_parent = (not married) and n_eligible > 0
    if n_eligible == 1:
        potlek_per = 13_700 if single_parent else 12_200
    elif n_eligible == 2:
        potlek_per = 14_800 if single_parent else 13_300
    else:
        potlek_per = 17_000 if single_parent else 16_000
    family_allowance_huf = n_eligible * potlek_per * 12
    net_with_benefits_huf = net_huf + family_allowance_huf

    return {
        "country": "Hungary",
        "label": "Hungary",
        "flag": "\U0001F1ED\U0001F1FA",
        "currency": "HUF",
        "gross_local": gross_huf, "gross_eur": gross_eur,
        "employer_cost_eur": employer_cost_eur, "total_cost_eur": total_cost_eur,
        "employer_rate": employer_rate,
        "social_security_eur": social_final / EUR_HUF,
        "income_tax_eur": income_tax / EUR_HUF,
        "family_credits_eur": (total_family_credit + family_allowance_huf) / EUR_HUF,
        "net_eur": net_eur,
        "net_with_benefits_eur": net_with_benefits_huf / EUR_HUF,
        "effective_rate": (social_final + income_tax) / gross_huf * 100 if gross_huf else 0,
        "monthly_net_eur": net_eur / 12,
        "breakdown": {
            "Gross salary": f"{gross_huf:,.0f} HUF (€{gross_eur:,.0f})",
            "Employee SS (18.5%)": f"-{social:,.0f} HUF",
            f"Family tax allowance ({dependents} dep.)": f"-{total_family_credit:,.0f} HUF" if total_family_credit else "N/A",
            "SS after allowance": f"-{social_final:,.0f} HUF" if family_tb_saving else f"-{social:,.0f} HUF",
            "Income tax (15% flat)": f"-{income_tax:,.0f} HUF" if not mother_exempt else "0 (mothers' exemption)",
            "Under-25 exemption": f"-{under25_saving:,.0f} HUF" if under25_saving else "N/A",
            f"Családi pótlék ({n_eligible} elig.)": f"+{family_allowance_huf:,.0f} HUF" if family_allowance_huf else "N/A",
            "_div1": "_",
            "Net salary": f"{net_huf:,.0f} HUF (€{net_eur:,.0f})",
            "Net + benefits": f"{net_with_benefits_huf:,.0f} HUF (€{net_with_benefits_huf/EUR_HUF:,.0f})",
            "_section_employer": "Employer side",
            "Szocho (13%)": f"+{employer_cost_huf:,.0f} HUF",
            "Total cost to employer": f"{gross_huf + employer_cost_huf:,.0f} HUF (€{total_cost_eur:,.0f})",
        },
    }


def calc_poland(gross_eur: float, married: bool, child_ages: list[int], age: int) -> dict:
    """Poland 2026: 12%/32% progressive + 13.71% ZUS (capped at 282,600) + 9% health."""
    gross_pln = gross_eur * EUR_PLN
    children = len(child_ages)

    zus_cap = 282_600   # 2026: 30 x forecast average wage (zus.pl)
    capped_base = min(gross_pln, zus_cap)
    pension = capped_base * 0.0976
    disability = capped_base * 0.015
    sickness = gross_pln * 0.0245
    social = pension + disability + sickness

    health_base = gross_pln - social
    health = health_base * 0.09

    # Employer: pension 9.76% + disability 6.5% under the same cap; accident ~1.67%,
    # Labour Fund 2.45% and FGSP 0.10% on all pay
    employer_cost_pln = capped_base * 0.1626 + gross_pln * 0.0422
    employer_rate = employer_cost_pln / gross_pln if gross_pln else 0
    employer_cost_eur = employer_cost_pln / EUR_PLN
    total_cost_eur = gross_eur + employer_cost_eur

    kup = 250 * 12
    taxable = max(gross_pln - social - kup, 0)

    def pit(base: float) -> float:
        return base * 0.12 if base <= 120_000 else 120_000 * 0.12 + (base - 120_000) * 0.32

    raw_tax = pit(taxable)
    tax_free_credit = 3_600
    income_tax = max(raw_tax - tax_free_credit, 0)

    under26_saving = 0
    if age < 26:
        exempt_taxable = min(taxable, 85_528)
        under26_saving = min(pit(exempt_taxable), income_tax)
        income_tax = max(income_tax - under26_saving, 0)

    # Child relief: 1,112.04 each for the first two, 2,000.04 third, 2,700 fourth and later.
    # With a single child only below 112,000 of income (married or single parent).
    eligible_kids = [ca for ca in child_ages if ca < 25]
    child_credit = 0.0
    if not (len(eligible_kids) == 1 and taxable > 112_000):
        for idx in range(len(eligible_kids)):
            child_credit += 1_112.04 if idx < 2 else 2_000.04 if idx == 2 else 2_700
    # Relief above the tax is refunded, up to the social and health contributions paid
    refund = min(max(child_credit - income_tax, 0), social + health)
    income_tax = max(income_tax - child_credit, 0) - refund

    kids_under_18 = sum(1 for ca in child_ages if ca < 18)
    family_800 = kids_under_18 * 800 * 12

    net_pln = gross_pln - social - health - income_tax
    net_eur = net_pln / EUR_PLN
    net_with_benefits_pln = net_pln + family_800

    return {
        "country": "Poland",
        "label": "Poland",
        "flag": "\U0001F1F5\U0001F1F1",
        "currency": "PLN",
        "gross_local": gross_pln, "gross_eur": gross_eur,
        "employer_cost_eur": employer_cost_eur, "total_cost_eur": total_cost_eur,
        "employer_rate": employer_rate,
        "social_security_eur": (social + health) / EUR_PLN,
        "income_tax_eur": income_tax / EUR_PLN,
        "family_credits_eur": (child_credit + family_800) / EUR_PLN,
        "net_eur": net_eur,
        "net_with_benefits_eur": net_with_benefits_pln / EUR_PLN,
        "effective_rate": (social + health + income_tax) / gross_pln * 100 if gross_pln else 0,
        "monthly_net_eur": net_eur / 12,
        "breakdown": {
            "Gross salary": f"{gross_pln:,.0f} PLN (€{gross_eur:,.0f})",
            "ZUS pension+disab. (capped at 282,600)": f"-{pension + disability:,.0f} PLN",
            "ZUS sickness (2.45%)": f"-{sickness:,.0f} PLN",
            "Health insurance (9%)": f"-{health:,.0f} PLN",
            "Income tax (12%/32% after credits)": f"-{income_tax:,.0f} PLN" if income_tax >= 0 else f"+{-income_tax:,.0f} PLN refund",
            f"Child relief ({len(eligible_kids)} elig.)": f"-{child_credit:,.0f} PLN" if child_credit else "N/A",
            "Under-26 exemption": f"-{under26_saving:,.0f} PLN" if under26_saving else "N/A",
            f"800+ ({kids_under_18} child. <18)": f"+{family_800:,.0f} PLN" if family_800 else "N/A",
            "_div1": "_",
            "Net salary": f"{net_pln:,.0f} PLN (€{net_eur:,.0f})",
            "Net + benefits": f"{net_with_benefits_pln:,.0f} PLN (€{net_with_benefits_pln/EUR_PLN:,.0f})",
            "_section_employer": "Employer side",
            f"Employer ZUS ({employer_rate*100:.1f}%)": f"+{employer_cost_pln:,.0f} PLN",
            "Total cost to employer": f"{gross_pln + employer_cost_pln:,.0f} PLN (€{total_cost_eur:,.0f})",
        },
    }


def lamal_household_chf(married: bool, child_ages: list[int],
                        adult_premium_chf: float) -> tuple[float, dict]:
    """Mandatory Swiss health insurance for the household. Returns (total_chf, parts)."""
    # Geneva LAMal age bands: 0-18 (~28% of adult), 19-25 (~82%), 26+ (full).
    child_ratio = 0.28
    young_ratio = 0.82
    n_adults = 1 + (1 if married else 0)
    n_children = sum(1 for a in child_ages if a <= 18)
    n_young = sum(1 for a in child_ages if 19 <= a <= 25)
    adults_total = n_adults * adult_premium_chf
    children_total = n_children * adult_premium_chf * child_ratio
    young_total = n_young * adult_premium_chf * young_ratio
    total = adults_total + children_total + young_total
    return total, {
        "adults": (n_adults, adults_total),
        "children": (n_children, children_total),
        "young_adults": (n_young, young_total),
    }


def calc_geneva_resident(gross_eur: float, married: bool, child_ages: list[int],
                         age: int, centimes_pct: float = 45.49,
                         lamal_adult_chf: float = 5_500.0) -> dict:
    """Geneva resident 2026: ordinary taxation (filed declaration), City of Geneva centimes."""
    children = len(child_ages)
    gross_chf = gross_eur * EUR_CHF

    social_chf, social_parts = swiss_social_employee(gross_chf, age)
    employer_cost_chf, employer_parts = swiss_social_employer(gross_chf, age)
    total_cost_chf = gross_chf + employer_cost_chf

    lamal_chf, lamal_parts = lamal_household_chf(married, child_ages, lamal_adult_chf)

    # Geneva (ICC): flat professional expenses 3%, min 641, max 1,817 (covers commute and
    # meals); actual health premiums (caps are about twice the federal average); no personal
    # deduction (the 0% band is the allowance); 13,698 per child.
    icc_pro = min(max(gross_chf * 0.03, 641), 1_817)
    n_adult_prem = 1 + (1 if married else 0)
    lamal_cap_icc = n_adult_prem * 17_122 + sum(3_965 if a <= 18 else 12_842 for a in child_ages if a <= 25)
    lamal_deductible = min(lamal_chf, lamal_cap_icc)
    icc_taxable = max(gross_chf - social_chf - icc_pro - lamal_deductible - children * 13_698, 0)
    icc_tax = icc_geneva(icc_taxable, married or children > 0, centimes_pct)

    # Federal (IFD) 2026: professional 3% (2,000 to 4,000), commute ~700, meals 1,600 (half
    # rate), flat insurance deduction 1,800 / 3,700 + 700 per child, 6,800 per child, 2,800 married
    ifd_pro = min(max(gross_chf * 0.03, 2_000), 4_000)
    ifd_insurance = min(lamal_chf, (3_700 if married else 1_800) + 700 * children)
    ifd_taxable = max(
        gross_chf - social_chf - ifd_pro - 700 - 1_600 - ifd_insurance
        - children * 6_800 - (2_800 if married else 0), 0
    )
    ifd_tax = ifd_federal(ifd_taxable, married, children)

    income_tax_chf = icc_tax + ifd_tax

    af_chf = 0.0
    eligible = [ca for ca in child_ages if ca <= 25]
    for rank, ca in enumerate(eligible, start=1):
        if ca <= 15:
            af_chf += (411 if rank >= 3 else 311) * 12
        else:
            af_chf += (515 if rank >= 3 else 415) * 12

    net_chf = gross_chf - social_chf - income_tax_chf - lamal_chf
    net_with_benefits_chf = net_chf + af_chf

    net_eur = net_chf / EUR_CHF
    employer_cost_eur = employer_cost_chf / EUR_CHF
    total_cost_eur = total_cost_chf / EUR_CHF

    return {
        "country": "Geneva (resident)",
        "label": "Geneva resident",
        "flag": "\U0001F1E8\U0001F1ED",
        "currency": "CHF",
        "gross_local": gross_chf, "gross_eur": gross_eur,
        "employer_cost_eur": employer_cost_eur, "total_cost_eur": total_cost_eur,
        "employer_rate": employer_cost_chf / gross_chf if gross_chf else 0,
        "social_security_eur": (social_chf + lamal_chf) / EUR_CHF,
        "income_tax_eur": income_tax_chf / EUR_CHF,
        "family_credits_eur": af_chf / EUR_CHF,
        "net_eur": net_eur,
        "net_with_benefits_eur": net_with_benefits_chf / EUR_CHF,
        "effective_rate": (social_chf + income_tax_chf + lamal_chf) / gross_chf * 100 if gross_chf else 0,
        "monthly_net_eur": net_eur / 12,
        "breakdown": {
            "Gross salary": f"CHF {gross_chf:,.0f} (€{gross_eur:,.0f})",
            "Swiss social (employee)": f"-CHF {social_chf:,.0f}",
            "  AVS/AI/APG 5.30%": f"-CHF {social_parts['AVS/AI/APG (5.30%)']:,.0f}",
            "  AC + AANP + AMat": f"-CHF {social_parts['AC (1.1% to 148,200)'] + social_parts['AANP non-occupational accident (1.20%)'] + social_parts['AMat Geneva (0.029%)']:,.0f}",
            f"  LPP age {age} (employee half)": f"-CHF {[v for k, v in social_parts.items() if k.startswith('LPP')][0]:,.0f}",
            f"ICC Geneva (canton + commune {centimes_pct:.2f}%)": f"-CHF {icc_tax:,.0f}",
            "IFD federal": f"-CHF {ifd_tax:,.0f}",
            f"LAMal household ({lamal_parts['adults'][0]}A+{lamal_parts['children'][0]}C+{lamal_parts['young_adults'][0]}YA)": f"-CHF {lamal_chf:,.0f}",
            f"Allocations familiales ({len(eligible)} elig.)": f"+CHF {af_chf:,.0f}" if af_chf else "N/A",
            "_div1": "_",
            "Net salary (after LAMal)": f"CHF {net_chf:,.0f} (€{net_eur:,.0f})",
            "Net + benefits": f"CHF {net_with_benefits_chf:,.0f} (€{net_with_benefits_chf/EUR_CHF:,.0f})",
            "_section_employer": "Employer side",
            f"Employer charges (~{employer_cost_chf/gross_chf*100:.1f}%)": f"+CHF {employer_cost_chf:,.0f}",
            "Total cost to employer": f"CHF {total_cost_chf:,.0f} (€{total_cost_eur:,.0f})",
        },
    }


def calc_frontalier(gross_eur: float, married: bool, child_ages: list[int],
                    age: int, centimes_pct: float = 45.49) -> dict:
    """Frontalier 2026: lives in France, works in Geneva. Geneva tax (quasi-resident), French health contribution."""
    children = len(child_ages)
    gross_chf = gross_eur * EUR_CHF

    social_chf, social_parts = swiss_social_employee(gross_chf, age)
    employer_cost_chf, _ = swiss_social_employer(gross_chf, age)
    total_cost_chf = gross_chf + employer_cost_chf

    # Geneva tax: model as ordinary taxation (impôt à la source converges
    # for income > 120k via TOU; for lower incomes the at-source tariff is
    # in the same ballpark, ~5-10% margin).
    # French health contribution of frontaliers (CMU/PUMa): 8% of income above 25% of the
    # PASS (48,060 in 2026, so 12,015). The real base is the income of two years earlier.
    income_eur_for_french = (gross_chf - social_chf) / EUR_CHF
    cmu_threshold = 12_015
    cmu_eur = max(income_eur_for_french - cmu_threshold, 0) * 0.08
    cmu_chf = cmu_eur * EUR_CHF

    # Geneva tax: modelled as ordinary taxation, which a quasi-resident can ask for every year
    # (TOU). The 2026 at-source A0 rates are close: 13.3% at 100k, 17.9% at 150k, 21.3% at 200k.
    icc_pro = min(max(gross_chf * 0.03, 641), 1_817)
    icc_taxable = max(gross_chf - social_chf - icc_pro - cmu_chf - children * 13_698, 0)
    icc_tax = icc_geneva(icc_taxable, married or children > 0, centimes_pct)
    ifd_pro = min(max(gross_chf * 0.03, 2_000), 4_000)
    ifd_insurance = min(cmu_chf, (3_700 if married else 1_800) + 700 * children)
    ifd_taxable = max(
        gross_chf - social_chf - ifd_pro - 700 - 1_600 - ifd_insurance
        - children * 6_800 - (2_800 if married else 0), 0
    )
    ifd_tax = ifd_federal(ifd_taxable, married, children)
    swiss_tax_chf = icc_tax + ifd_tax
    swiss_tax_chf = icc_tax + ifd_tax

    # Family allowances: paid by Geneva employer in CHF (frontaliers entitled).
    af_chf = 0.0
    eligible = [ca for ca in child_ages if ca <= 25]
    for rank, ca in enumerate(eligible, start=1):
        if ca <= 15:
            af_chf += (411 if rank >= 3 else 311) * 12
        else:
            af_chf += (515 if rank >= 3 else 415) * 12

    net_chf = gross_chf - social_chf - swiss_tax_chf - cmu_chf
    net_with_benefits_chf = net_chf + af_chf

    net_eur = net_chf / EUR_CHF
    employer_cost_eur = employer_cost_chf / EUR_CHF
    total_cost_eur = total_cost_chf / EUR_CHF

    return {
        "country": "Frontalier (FR/GE)",
        "label": "Frontalier (FR + GE)",
        "flag": "\U0001F1EB\U0001F1F7\U0001F1E8\U0001F1ED",
        "currency": "CHF",
        "gross_local": gross_chf, "gross_eur": gross_eur,
        "employer_cost_eur": employer_cost_eur, "total_cost_eur": total_cost_eur,
        "employer_rate": employer_cost_chf / gross_chf if gross_chf else 0,
        "social_security_eur": (social_chf + cmu_chf) / EUR_CHF,
        "income_tax_eur": swiss_tax_chf / EUR_CHF,
        "family_credits_eur": af_chf / EUR_CHF,
        "net_eur": net_eur,
        "net_with_benefits_eur": net_with_benefits_chf / EUR_CHF,
        "effective_rate": (social_chf + swiss_tax_chf + cmu_chf) / gross_chf * 100 if gross_chf else 0,
        "monthly_net_eur": net_eur / 12,
        "breakdown": {
            "Gross salary": f"CHF {gross_chf:,.0f} (€{gross_eur:,.0f})",
            "Swiss social (employee)": f"-CHF {social_chf:,.0f}",
            "  AVS/AI/APG 5.30%": f"-CHF {social_parts['AVS/AI/APG (5.30%)']:,.0f}",
            "  AC + AANP + AMat": f"-CHF {social_parts['AC (1.1% to 148,200)'] + social_parts['AANP non-occupational accident (1.20%)'] + social_parts['AMat Geneva (0.029%)']:,.0f}",
            f"  LPP age {age} (employee half)": f"-CHF {[v for k, v in social_parts.items() if k.startswith('LPP')][0]:,.0f}",
            "Geneva tax (ICC + IFD, quasi-resident)": f"-CHF {swiss_tax_chf:,.0f}",
            "French health contribution (8%)": f"-CHF {cmu_chf:,.0f}",
            "French income tax on Swiss salary": "0 (treaty exemption)",
            f"Allocations familiales GE ({len(eligible)} elig.)": f"+CHF {af_chf:,.0f}" if af_chf else "N/A",
            "_div1": "_",
            "Net salary": f"CHF {net_chf:,.0f} (€{net_eur:,.0f})",
            "Net + benefits": f"CHF {net_with_benefits_chf:,.0f} (€{net_with_benefits_chf/EUR_CHF:,.0f})",
            "_section_employer": "Employer side",
            f"Employer charges (~{employer_cost_chf/gross_chf*100:.1f}%)": f"+CHF {employer_cost_chf:,.0f}",
            "Total cost to employer": f"CHF {total_cost_chf:,.0f} (€{total_cost_eur:,.0f})",
        },
    }


# ════════════════════════════════════════════════════════════════════════════
#  STREAMLIT UI
# ════════════════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="Salary Tax Comparator v2",
    page_icon="\U0001F4B0",
    layout="wide",
)

st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; max-width: 1600px; }

    /* Situation cards */
    .sit-card {
        background: linear-gradient(155deg, #1e1e2e 0%, #2a2a40 60%, #2d2540 100%);
        border: 2px solid #3d3d5c;
        border-radius: 18px;
        padding: 22px 24px;
        margin: 6px 8px 22px 8px;
        min-height: 270px;
        position: relative;
        overflow: hidden;
        box-shadow: 0 4px 14px rgba(0,0,0,0.3);
    }
    .sit-card.is-best {
        border-color: #fbbf24;
        box-shadow: 0 0 18px rgba(251, 191, 36, 0.25), 0 4px 14px rgba(0,0,0,0.3);
    }
    .sit-card.is-cheap-emp {
        border-bottom: 4px solid #34d399;
    }
    .sit-card .sc-head {
        display: flex; justify-content: space-between; align-items: baseline;
        margin-bottom: 14px;
    }
    .sit-card .sc-name {
        font-size: 1.05rem; font-weight: 600; color: #e5e7eb;
    }
    .sit-card .sc-flag { font-size: 1.4rem; }
    .sit-card .sc-net {
        font-size: 2.3rem; font-weight: 800; color: #fff;
        line-height: 1.1;
    }
    .sit-card .sc-meta {
        font-size: 0.85rem; color: #9ca3af; margin-top: 4px;
    }
    .sit-card .sc-tax-pill {
        display: inline-block; background: rgba(248, 113, 113, 0.18);
        color: #fca5a5; font-size: 0.78rem; font-weight: 600;
        padding: 2px 10px; border-radius: 999px; margin-top: 8px;
    }
    .sit-card .sc-divider {
        border: none; border-top: 1px dashed #4a4a6c;
        margin: 16px 0 12px 0;
    }
    .sit-card .sc-emp-label {
        font-size: 0.72rem; color: #c4b5fd;
        text-transform: uppercase; letter-spacing: 0.6px;
        font-weight: 600;
    }
    .sit-card .sc-emp-val {
        font-size: 1.55rem; font-weight: 700; color: #ddd6fe;
        margin-top: 2px;
    }
    .sit-card .sc-emp-sub {
        font-size: 0.78rem; color: #a78bfa; margin-top: 2px;
    }

    /* FX panel in sidebar */
    .fx-line {
        font-family: ui-monospace, monospace; font-size: 0.85rem;
        background: rgba(99, 102, 241, 0.1); border-radius: 6px;
        padding: 4px 8px; margin: 2px 0;
    }
    .fx-stamp {
        font-size: 0.72rem; color: #9ca3af; margin-top: 6px;
    }

    .stExpander { border: 1px solid #3d3d5c; border-radius: 8px; }
    h1 { text-align: center; }
</style>
""", unsafe_allow_html=True)

st.title("\U0001F4B0 Salary Tax Comparator v2")
st.caption("AT, HU, PL, FR + Geneva resident + Frontalier (FR/GE). 2026 tax rules. Total employer cost shown for each.")

# ── Sidebar ──
with st.sidebar:
    st.header("\U0001F4CB Your Profile")

    gross = st.slider(
        "Gross annual salary (€)", 15_000, 400_000, 80_000, step=1_000,
        help="Annual gross salary in EUR. For Swiss situations, converted to CHF via the rate below.",
    )

    st.divider()

    married = st.toggle("Married / civil partnership", value=False)
    num_children = st.slider("Number of children", 0, 5, 0)

    child_ages = []
    if num_children > 0:
        st.caption("Age of each child")
        child_cols = st.columns(min(num_children, 3))
        for i in range(num_children):
            with child_cols[i % min(num_children, 3)]:
                ca = st.number_input(
                    f"Child {i+1}",
                    min_value=0, max_value=25, value=min(5 + i * 3, 18),
                    key=f"child_age_{i}",
                )
                child_ages.append(ca)

    age = st.slider("Your age", 18, 65, 40)
    mother = st.toggle(
        "I am the mother (Hungary)", value=False,
        help="Hungary 2026: mothers pay no personal income tax on wages with 3+ children, "
             "with 2 children if aged 40 or less, or under 30 with a child. Social contribution stays due.",
    )

    st.divider()
    st.subheader("\U0001F1E8\U0001F1ED Geneva options")
    centimes_pct = st.number_input(
        "Communal centimes additionnels", value=45.49, step=0.5,
        help="City of Geneva: 45.49. Other communes range from about 25 to 51. "
             "The cantonal part (47.5 centimes, 12% cut, +1 for home care) is applied automatically.",
    )
    lamal_adult = st.number_input(
        "LAMal premium per adult (CHF/yr)", min_value=3_000, max_value=10_000,
        value=5_500, step=100,
        help="Mandatory Swiss health insurance for the resident. Geneva: roughly 3,500 (HMO, cheapest) to 7,000 (standard 300 CHF deductible) a year. Children pay ~28%, young adults 19-25 ~82% of the adult premium.",
    )

    st.divider()
    st.subheader("\U0001F4B1 Exchange rates")
    rates = fetch_fx_rates()
    src_label = {"yfinance": "yfinance", "fallback": "fallback"}
    fx_lines = []
    for key, lbl, fmt in [
        ("EUR_HUF", "EUR/HUF", "{:.2f}"),
        ("EUR_PLN", "EUR/PLN", "{:.4f}"),
        ("EUR_CHF", "EUR/CHF", "{:.4f}"),
    ]:
        val, src, dt = rates[key]
        marker = "live" if src == "yfinance" else "fallback"
        date_str = f" • {dt}" if dt else ""
        fx_lines.append(
            f"<div class='fx-line'><b>{lbl}</b> {fmt.format(val)} "
            f"<span style='color:#6b7280; font-size:0.72rem'>({marker}{date_str})</span></div>"
        )
    st.markdown("".join(fx_lines), unsafe_allow_html=True)
    st.markdown(
        f"<div class='fx-stamp'>Cached for 1h. Fetched {datetime.now().strftime('%H:%M')}.</div>",
        unsafe_allow_html=True,
    )

    st.markdown("**Override** (optional)")
    col_fx1, col_fx2 = st.columns(2)
    with col_fx1:
        eur_huf = st.number_input("EUR/HUF", value=float(rates["EUR_HUF"][0]), step=1.0,
                                  format="%.2f", key="o_huf")
        eur_chf = st.number_input("EUR/CHF", value=float(rates["EUR_CHF"][0]), step=0.005,
                                  format="%.4f", key="o_chf")
    with col_fx2:
        eur_pln = st.number_input("EUR/PLN", value=float(rates["EUR_PLN"][0]), step=0.01,
                                  format="%.4f", key="o_pln")

# Apply user FX rates to module globals
import sys
this = sys.modules[__name__]
this.EUR_HUF = eur_huf
this.EUR_PLN = eur_pln
this.EUR_CHF = eur_chf

# ── Compute ──
results = [
    calc_france(gross, married, child_ages, age),
    calc_austria(gross, married, child_ages, age),
    calc_hungary(gross, married, child_ages, age, mother),
    calc_poland(gross, married, child_ages, age),
    calc_geneva_resident(gross, married, child_ages, age, centimes_pct, float(lamal_adult)),
    calc_frontalier(gross, married, child_ages, age, centimes_pct),
]

# ══════════════════════════════════════════════════════════════════════
#  TOP ROW, NET + EMPLOYER COST
# ══════════════════════════════════════════════════════════════════════

st.markdown("---")
st.subheader("\U0001F4CA Net salary and total employer cost")

best_net = max(r["net_eur"] for r in results)
cheapest_emp = min(r["total_cost_eur"] for r in results)


def render_situation_card(r: dict) -> str:
    classes = ["sit-card"]
    crown = ""
    cheap_badge = ""
    if r["net_eur"] == best_net:
        classes.append("is-best")
        crown = " \U0001F451"
    if r["total_cost_eur"] == cheapest_emp:
        classes.append("is-cheap-emp")
        cheap_badge = " \U0001F4B8"
    return (
        f"<div class='{' '.join(classes)}'>"
        f"<div class='sc-head'>"
        f"<div><span class='sc-flag'>{r['flag']}</span>"
        f" <span class='sc-name'>{r['label']}{crown}</span></div>"
        f"</div>"
        f"<div class='sc-net'>€{r['net_eur']:,.0f}</div>"
        f"<div class='sc-meta'>€{r['monthly_net_eur']:,.0f} / month</div>"
        f"<div class='sc-tax-pill'>{r['effective_rate']:.1f}% effective tax</div>"
        f"<hr class='sc-divider'>"
        f"<div class='sc-emp-label'>Total cost to employer{cheap_badge}</div>"
        f"<div class='sc-emp-val'>€{r['total_cost_eur']:,.0f}</div>"
        f"<div class='sc-emp-sub'>+€{r['employer_cost_eur']:,.0f} ({r['employer_rate']*100:.1f}%) on top of gross</div>"
        f"</div>"
    )


# 6 cards in 2 rows of 3
for row_start in (0, 3):
    cols = st.columns(3, gap="large")
    for j in range(3):
        i = row_start + j
        with cols[j]:
            st.markdown(render_situation_card(results[i]), unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════
#  CHARTS
# ══════════════════════════════════════════════════════════════════════

st.markdown("---")
st.subheader("\U0001F4CA Comparison charts")

tab1, tab2, tab3, tab4 = st.tabs([
    "\U0001F4B6 Net + tax breakdown",
    "\U0001F3E2 Total employer cost",
    "\U0001F4CB Effective tax %",
    "\U0001F4B0 Net + family benefits",
])

countries = [r["label"] for r in results]
country_colors = [COLORS[r["country"]] for r in results]

with tab1:
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Net Salary",
        x=countries,
        y=[r["net_eur"] for r in results],
        marker_color=country_colors,
        text=[f"€{r['net_eur']:,.0f}" for r in results],
        textposition="inside",
        textfont=dict(size=14, color="white"),
    ))
    fig.add_trace(go.Bar(
        name="Income Tax",
        x=countries,
        y=[r["income_tax_eur"] for r in results],
        marker_color="rgba(255,165,0,0.75)",
        text=[f"€{r['income_tax_eur']:,.0f}" for r in results],
        textposition="inside",
        textfont=dict(size=12, color="white"),
    ))
    fig.add_trace(go.Bar(
        name="Social Security",
        x=countries,
        y=[r["social_security_eur"] for r in results],
        marker_color="rgba(255,99,71,0.75)",
        text=[f"€{r['social_security_eur']:,.0f}" for r in results],
        textposition="inside",
        textfont=dict(size=12, color="white"),
    ))
    fig.update_layout(
        barmode="stack",
        height=460,
        yaxis_title="EUR",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        template="plotly_dark",
        margin=dict(t=60, b=80),
    )
    fig.add_hline(
        y=gross, line_dash="dot", line_color="gray",
        annotation_text=f"Gross: €{gross:,}", annotation_position="top left",
    )
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    fig2 = go.Figure()
    fig2.add_trace(go.Bar(
        name="Gross Salary",
        x=countries,
        y=[r["gross_eur"] for r in results],
        marker_color=country_colors,
        text=[f"€{r['gross_eur']:,.0f}" for r in results],
        textposition="inside",
        textfont=dict(size=13, color="white"),
    ))
    fig2.add_trace(go.Bar(
        name="Employer Charges",
        x=countries,
        y=[r["employer_cost_eur"] for r in results],
        marker_color="rgba(147,112,219,0.85)",
        text=[
            f"€{r['employer_cost_eur']:,.0f} ({r['employer_rate']*100:.0f}%)"
            for r in results
        ],
        textposition="inside",
        textfont=dict(size=13, color="white"),
    ))
    # Annotate total cost on top
    for i, r in enumerate(results):
        fig2.add_annotation(
            x=countries[i],
            y=r["total_cost_eur"],
            text=f"<b>€{r['total_cost_eur']:,.0f}</b>",
            showarrow=False,
            yshift=14,
            font=dict(size=14, color="white"),
        )
    fig2.update_layout(
        barmode="stack",
        height=460,
        yaxis_title="EUR (total cost to employer)",
        template="plotly_dark",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(t=80, b=80),
    )
    st.plotly_chart(fig2, use_container_width=True)
    st.caption(
        "Geneva resident and frontalier have the same employer cost: the employer "
        "doesn't see where the employee lives. France and Austria sit at the high "
        "end (43%, 30%); Hungary the lowest (13%)."
    )

with tab3:
    fig3 = go.Figure()
    for r in results:
        fig3.add_trace(go.Bar(
            name=r["label"],
            x=[r["label"]],
            y=[r["effective_rate"]],
            marker_color=COLORS[r["country"]],
            text=[f"{r['effective_rate']:.1f}%"],
            textposition="outside",
            textfont=dict(size=14),
            showlegend=False,
        ))
    fig3.update_layout(
        height=380,
        yaxis_title="% of Gross (employee social + income tax)",
        yaxis_range=[0, 60],
        template="plotly_dark",
        margin=dict(t=40, b=80),
    )
    st.plotly_chart(fig3, use_container_width=True)

with tab4:
    fig4 = go.Figure()
    fig4.add_trace(go.Bar(
        name="Net (no benefits)",
        x=countries,
        y=[r["net_eur"] for r in results],
        marker_color=country_colors,
        text=[f"€{r['net_eur']:,.0f}" for r in results],
        textposition="outside",
        textfont=dict(size=12),
    ))
    fig4.add_trace(go.Bar(
        name="Net + family benefits",
        x=countries,
        y=[r["net_with_benefits_eur"] for r in results],
        marker_color=country_colors,
        marker_pattern_shape="/",
        opacity=0.65,
        text=[f"€{r['net_with_benefits_eur']:,.0f}" for r in results],
        textposition="outside",
        textfont=dict(size=12),
    ))
    fig4.update_layout(
        barmode="group",
        height=420,
        yaxis_title="EUR",
        template="plotly_dark",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(t=60, b=80),
    )
    st.plotly_chart(fig4, use_container_width=True)

# ── Detailed breakdown ──
st.markdown("---")
st.subheader("\U0001F50D Detailed breakdown by situation")

cols2 = st.columns(2)
for i, r in enumerate(results):
    with cols2[i % 2]:
        with st.expander(
            f"{r['flag']} {r['label']}, Net €{r['net_eur']:,.0f}, Employer total €{r['total_cost_eur']:,.0f}",
            expanded=(i < 2),
        ):
            for label, value in r["breakdown"].items():
                if label.startswith("_section_"):
                    st.markdown(f"**{value}**")
                    st.divider()
                    continue
                if label.startswith("_div"):
                    st.divider()
                    continue
                col_l, col_r = st.columns([3, 2])
                with col_l:
                    if label.startswith(" "):
                        st.markdown(
                            f"<span style='color:#9ca3af; padding-left:1.5em'>&#x21B3; {label.strip()}</span>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(f"**{label}**")
                with col_r:
                    if value.startswith("-"):
                        st.markdown(f":red[{value}]")
                    elif value.startswith("+"):
                        st.markdown(f":green[{value}]")
                    else:
                        st.markdown(f"**{value}**")

# ── Verdict ──
st.markdown("---")
st.subheader("\U0001F3C6 Ranking")

ranked_net = sorted(results, key=lambda r: r["net_eur"], reverse=True)
ranked_benefits = sorted(results, key=lambda r: r["net_with_benefits_eur"], reverse=True)
ranked_employer = sorted(results, key=lambda r: r["total_cost_eur"])
ranked_tax_pct = sorted(results, key=lambda r: r["effective_rate"])

col_v1, col_v2, col_v3, col_v4 = st.columns(4)
medals = ["\U0001F947", "\U0001F948", "\U0001F949", "4️⃣", "5️⃣", "6️⃣"]

with col_v1:
    st.markdown("**Highest net salary**")
    for i, r in enumerate(ranked_net):
        st.markdown(f"{medals[i]} {r['flag']} {r['label']}: **€{r['net_eur']:,.0f}**")

with col_v2:
    st.markdown("**Net + family benefits**")
    for i, r in enumerate(ranked_benefits):
        st.markdown(f"{medals[i]} {r['flag']} {r['label']}: **€{r['net_with_benefits_eur']:,.0f}**")

with col_v3:
    st.markdown("**Lowest effective tax %**")
    for i, r in enumerate(ranked_tax_pct):
        st.markdown(f"{medals[i]} {r['flag']} {r['label']}: **{r['effective_rate']:.1f}%**")

with col_v4:
    st.markdown("**Cheapest for employer**")
    for i, r in enumerate(ranked_employer):
        st.markdown(f"{medals[i]} {r['flag']} {r['label']}: **€{r['total_cost_eur']:,.0f}**")

# ── Caveats ──
st.markdown("---")
with st.expander("⚠️ Important caveats and modeling assumptions"):
    st.markdown("""
**General**

- All numbers are simplified. Real tax situations include local taxes, employer benefits, optional pension contributions (Säule 3a, PER, IKE/IKZE, etc.), deductions for transport/meals/childcare not modeled here, and edge cases.
- Exchange rates are live (yfinance) and can be overridden in the sidebar.
- Children's ages affect: AT Familienbonus (drops at 18) and Familienbeihilfe (to 24), FR family allowances (to 20, age supplement from 15 in 2026) and ARS (6 to 18), HU családi pótlék (under 20), PL 800+ (under 18), PL/HU dependents (under 25), CH allowances (training rate from 16, up to 25).
- Sources for every 2026 figure are listed in the README.

**France**

- Income tax uses the barème of the 2026 finance law (the one applied during 2026, on 2025 income), with the décote and the family-quotient cap. Salaries earned in 2026 will be taxed under the 2027 finance law, not adopted yet (draft: +2.1% indexation).
- Family allowances are means-tested: full, half or quarter rate depending on income. The model uses the current year's taxable income instead of the one from two years earlier.
- Social charges are a 22.5% average; employer charges a 43% average, before the general reduction that lowers them sharply below about 3x the minimum wage.

**Austria**

- 14 salaries; social insurance capped per month (6,930) and on the 13th/14th together (13,860). The low-income Verkehrsabsetzbetrag top-up and the negative-tax refund are not modelled.
- AVAB/AEAB assumes a sole earner (partner income under 7,411) or a single parent.

**Hungary**

- The family tax allowance first cuts the 15% income tax; 15% of what is left comes off the 18.5% social contribution.
- The mothers' exemption applies to wages only, not the social contribution. The first-marriage allowance (24 months) is not modelled.

**Poland**

- Contract of employment (umowa o pracę), standard costs 250 PLN a month, PPK not included.
- Unused child relief is refunded up to the social and health contributions paid.

**Geneva resident**

- Models ordinary taxation (filed declaration, B/C permit or Swiss). At-source taxation for low-income foreign workers gives slightly different results.
- ICC = base tax × (1.475 × 0.88 + 0.01) cantonal + base tax × communal centimes (City of Geneva 45.49, adjustable). Married couples and single parents get full splitting.
- LPP (2nd pillar): legal minimum BVG by age band (7/10/15/18%), 50/50 split with employer. Many real plans are more generous (employee pays less, employer more).
- AANP rate (1.20%) varies by employer, typical range 0.5-2.5%.
- Geneva has no personal deduction (the 0% band up to 18,700 is the allowance); 13,698 CHF per child. Federal: 6,800 per child, 2,800 for married couples, 263 CHF rebate per child.
- **LAMal mandatory health insurance** for the whole household. Default: 5,500 CHF/yr per adult (Geneva, family-doctor model, standard 300 CHF deductible). Children pay ~28%, young adults 19-25 pay ~82%. Adjustable in sidebar. Premiums are deductible in full in Geneva (caps are about twice the average premium) and through a flat 1,800 / 3,700 CHF (+700 per child) federally. Premiums range from ~3,500 (HMO/telemedicine) to ~7,000 (standard model), which can swing net pay by 3-7k CHF a year.
- Optional 3a pillar deductions (~7,056 CHF/year) NOT included. They would reduce tax by 1,500-2,500 CHF for typical incomes.

**Frontalier (lives in France, works in Geneva)**

- Geneva is the special canton: tax stays in Switzerland (impôt à la source). Geneva pays France a 3.5% retrocession on frontalier wages.
- Swiss salary is **exempt** from French income tax under the FR/CH treaty for Geneva. Only declared in France for the "taux effectif" (impacts other French income, not modeled here).
- Health insurance: the model assumes the French scheme (8% of income above 25% of the PASS, 12,015 EUR in 2026; the real base is income from two years earlier). The alternative is Swiss LAMal (~3,500 to 7,000 CHF a year per adult). The choice is made once via the "droit d'option".
- Family allowances paid by the Geneva employer in CHF, like for Geneva residents.
- Income tax modelled as Geneva ordinary taxation, which a quasi-resident can ask for each year (TOU, at least 90% of household income taxed in Switzerland). For a single person the 2026 at-source A0 rate is about 1.3 points lower (13.3% at 100k, 17.9% at 150k), so the model is slightly conservative.
- No CSG/CRDS on Swiss salary (treaty exemption).
- No French taxe d'habitation, foncière, etc. modeled (apply on French residence regardless).

**Employer cost**

- Geneva resident and frontalier have **identical employer cost**: the employer doesn't see where the employee lives. The 3.5% retrocession from Geneva to France is paid by the canton, not the employer.
- France: ~43% on gross (health, pension, unemployment, family fund, formation, transport, AT/MP).
- Austria: ~29.6% below the contribution cap (social insurance 20.98%, MV, DB, DZ, Kommunalsteuer), lower above it.
- Poland: ~20.5% below the 282,600 PLN cap, about 4.2% above it (accident, Labour Fund, FGSP).
- Hungary: ~13% (szociális hozzájárulási adó).
- Switzerland (Geneva): ~17 to 22% depending on age (LPP scales steeply 25 -> 65).

**Not financial or legal advice**. For real decisions, consult a fiduciaire / fiscaliste / steuerberater on both sides of the border.
""")

st.markdown("---")
st.caption("Built for personal scenario planning. Tax rules approximate 2026 legislation. Not financial advice.")
