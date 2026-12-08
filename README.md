# Salary Tax Comparator v2

**Live demo: https://salary-compare-v2.streamlit.app/**

Interactive web app comparing **gross-to-net salary** and **total cost to employer** across six situations:

1. France
2. Austria
3. Hungary
4. Poland
5. **Geneva resident** (lives and works in Geneva)
6. **Frontalier** (lives in France, works in Geneva, commutes daily)

Built with Streamlit + Plotly. Tax rules: 2026 legislation, checked against official sources (listed at the end).

This is a follow-up to the original 4-country `salary-compare` repo, with the cost-of-living adjustment removed and total employer cost surfaced as a primary metric on every card.

## What's new vs v1

- Two Swiss situations modeled: Geneva resident and Geneva-employed frontalier living in France.
- Cost-of-living adjustment dropped (compare straight EUR figures only).
- Total employer cost shown prominently on every card, not buried in a separate section.
- Configurable Geneva communal centimes (default 45.49 for the City of Geneva).
- Configurable EUR/CHF rate alongside EUR/HUF and EUR/PLN.
- Gross slider extended to €400k (Swiss salaries run higher).

## Tax modeling

### France, Austria, Hungary, Poland

Same models as v1. Brief recap:

| Country | Employee load | Employer | Notes |
|---------|--------------|----------|-------|
| France | ~22.5% social + income tax (2026 finance law barème), family-quotient cap, décote | ~43% | Means-tested allocations familiales, ARS school allowance |
| Austria | 18.07% SS capped per month + progressive tariff (14 salaries) + Verkehrsabsetzbetrag | ~29.6% | Familienbonus Plus, AVAB/AEAB, Familienbeihilfe, Kinderabsetzbetrag |
| Hungary | 18.5% TB + 15% SZJA | ~13% | Doubled family tax allowance, under-25 and mothers' exemptions, családi pótlék |
| Poland | ~13.7% ZUS (capped at 282,600 PLN) + 9% health + 12/32% PIT | ~20.5% below the cap | 800+, child relief with refund |

### Geneva resident

- **Social** (employee side, total ~12 to 18% depending on age):
  - AVS/AI/APG 5.30% (no cap)
  - AC 1.1% to 148,200 CHF (the 0.5% solidarity rate above it ended in 2023)
  - AANP non-occupational accident ~1.20% (varies by insurer)
  - AMat Geneva 0.029%
  - LPP 2nd pillar, age-banded (7/10/15/18% total, 50/50 split) on the coordinated salary (2026: entry 22,680, coordination 26,460, upper limit 90,720, minimum 3,780)
- **ICC Geneva**: 2026 base tariff (0% to 18,700, then 7.3% up to 18%) gives a base tax B. Married couples and single parents get full splitting (2 × tax on half the income). Total = B × (1.475 × 0.88 + 0.01) cantonal + B × communal centimes (City of Geneva 45.49), so 1.763 × B in the city.
- **IFD federal**: 2026 tariff, 0 to 13.2% marginal, flat 11.5% from 794,000 single / 941,400 married; 263 CHF rebate per child.
- **Deductions**: Geneva has no personal deduction (the 0% band is the allowance), 13,698 per child, flat professional expenses 3% (641 to 1,817), health premiums in full. Federal: professional 3% (2,000 to 4,000), commute ~700, meals 1,600, flat insurance 1,800 / 3,700 + 700 per child, 6,800 per child, 2,800 for married couples.
- **Allocations familiales** (paid by the employer's fund, received as a benefit): 311 CHF a month per child, 411 from the 3rd; 415 in training (16 to 25), 515 from the 3rd.

### Frontalier (lives France, works Geneva)

The tricky case. Geneva is the **special canton**: tax stays in Switzerland under the 1973 agreement (vs the 1983 agreement for Vaud/Berne/etc. where tax goes to France).

- **Swiss social**: same as Geneva resident (Swiss employer applies them regardless of residence).
- **Swiss tax**: impôt à la source in Geneva. Modelled as Geneva ordinary taxation, which a quasi-resident (at least 90% of household income taxed in Switzerland) can ask for every year (TOU). For a single person the 2026 at-source A0 rate is about 1.3 points lower (13.3% at 100k CHF, 17.9% at 150k), so the model is slightly conservative.
- **French income tax on Swiss salary**: zero (treaty exemption). Salary is declared in France for the "taux effectif" calculation only.
- **No CSG / CRDS** on Swiss salary.
- **Health insurance**: the model assumes the **French scheme for frontaliers** at 8% of income above 25% of the PASS (12,015 EUR in 2026; the real base is income from two years earlier). The alternative is Swiss LAMal (~3,500 to 7,000 CHF/year per adult, plus deductible). The choice is made once via the "droit d'option" and is not normally reversible.
- **Family allowances**: paid by the Geneva employer's caisse, in CHF, like for residents. Frontaliers are entitled.
- **Geneva to France retrocession**: Geneva pays France 3.5% of frontalier wages directly, this is funded by the canton, not by the employee or the employer.

### Employer cost

**Identical** for Geneva resident and frontalier. The employer doesn't see where the employee lives. ~17 to 22% on top of gross depending on age (LPP scales).

## Quick start

```bash
cd salary-compare-v2
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Opens at http://localhost:8501.

## Sidebar controls

| Control | Range | Default |
|---------|-------|---------|
| Gross annual salary | 15,000 to 400,000 EUR | 80,000 |
| Married / civil partnership | toggle | off |
| Number of children | 0 to 5 | 0 |
| Age of each child | 0 to 25 | auto |
| Your age | 18 to 65 | 40 |
| I am the mother (Hungary) | toggle | off |
| Communal centimes (GE) | adjustable | 45.49 (City of Geneva) |
| EUR/HUF, EUR/PLN, EUR/CHF | live from yfinance, can be overridden | |

## Caveats

This is a comparison tool, not a tax advisor. Real situations involve more deductions (3a pillar, PER, IKE/IKZE, childcare, charitable giving), local variations (commune in Switzerland, département in France), employer-specific benefits, edge cases on age boundaries, and treaty nuances. Numbers are approximate to within ~5 to 10%. Consult a fiduciaire / fiscaliste / steuerberater for real decisions, especially on cross-border situations.

## Sources (2026)

Every parameter was checked on 8 December 2026 against these official pages.

- **France**: [barème 2026 (service-public)](https://www.service-public.gouv.fr/particuliers/actualites/A18045), [aide-mémoire IR 2026 (impots.gouv)](https://www.impots.gouv.fr/www2/fichiers/documentation/brochure/ir_2026/pdf_som/aide_memoire.pdf), [allocations familiales (caf.fr)](https://www.caf.fr/professionnels/offres-et-services/accompagnement-des-allocataires/bareme-allocations-familiales), [ARS (service-public)](https://www.service-public.gouv.fr/particuliers/vosdroits/F1878), [PASS 2026](https://www.service-public.gouv.fr/entreprendre/actualites/A15386). Salaries earned in 2026 will be taxed under the 2027 finance law, not adopted yet.
- **Austria**: [tariff and credits (BMF)](https://www.bmf.gv.at/themen/steuern/arbeitnehmerveranlagung/steuertarif-steuerabsetzbetraege/steuertarif-steuerabsetzbetraege.html), [social insurance 2026 (WKO)](https://www.wko.at/entlohnung/beitragswesen-dienstnehmer-2026), [§ 67 EStG](https://www.ris.bka.gv.at/NormDokument.wxe?Abfrage=Bundesnormen&Gesetzesnummer=10004570&Paragraf=67), [family benefits (Bundeskanzleramt)](https://www.bundeskanzleramt.gv.at/familienportal/aktuell/hoehe-der-familienleistungen.html).
- **Hungary**: [Szja tv.](https://njt.jog.gov.hu/jogszabaly/1995-117-00-00), [NAV: mothers of two children](https://nav.gov.hu/ado/szja/Ket_gyermeket_nevelo_anyak_kedvezmenye), [NAV: under-25 allowance](https://nav.gov.hu/szja/ujdonsagok-tudnivalok/25-ev-alatti-fiatalok-kedvezmenye), [Cst. (családi pótlék)](https://njt.jog.gov.hu/jogszabaly/1998-84-00-00).
- **Poland**: [ZUS 2026 contributions](https://www.zus.pl/-/nowe-wysoko%C5%9Bci-sk%C5%82adek-na-ubezpieczenia-spo%C5%82eczne-w-2026-r.), [PIT rates (podatki.gov.pl)](https://podatki.gov.pl/podatki-firmowe/pit/stawki-i-limity), [child relief](https://podatki.gov.pl/ulgi-i-odliczenia/ulga-na-dziecko-pit), [800+ (gov.pl)](https://www.gov.pl/web/rodzina/najwazniejsze-informacje-o-programie-rodzina-502).
- **Switzerland and Geneva**: [social insurance 2026 (OFAS)](https://sozialversicherungen.admin.ch/fr/d/6877/download), [LPP thresholds](https://www.bsv.admin.ch/dam/fr/sd-web/GZplHByBJoFc/Internet_Masszahlenarticles_25_26_f.pdf), [IFD 2026 tariff (ESTV)](https://www.estv.admin.ch/dam/de/sd-web/vFK3ntWLQ4s4/2-215-D-2025-d.pdf), [Geneva tariff and deductions 2026](https://silgeneve.ch/legis/data/rsg_D3_08P05.htm), [Geneva centimes (ESTV sheet)](https://www.estv2.admin.ch/stp/kb/ge-fr.pdf), [family allowances 2026 (OFAS)](https://www.bsv.admin.ch/dam/fr/sd-web/acU7RgJgeisY/Arten%20und%20Ans%C3%A4tze%20der%20Familienzulagen_2026.pdf), [Geneva at-source rates 2026](https://www.ge.ch/document/41802/telecharger), [TOU](https://www.ge.ch/taxation-ordinaire-ulterieure-tou/quand-demander-annoncer-tou).

## License

MIT.
