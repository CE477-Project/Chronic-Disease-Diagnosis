# CE477 NHANES 2011-2023 Data

NHANES (National Health and Nutrition Examination Survey) is a national health survey run by the CDC's National Center for Health Statistics. Every participant has an interview at home, a physical examination in a mobile examination center, and blood and urine tests. Data are released in two-year cycles and are public.

- Home page: https://wwwn.cdc.gov/nchs/nhanes/
- Variable search: https://wwwn.cdc.gov/nchs/nhanes/search/default.aspx

## Repository contents

| File | Content |
|---|---|
| `data/merged/nhanes_2011_2023_pooled.csv.gz` | All five releases merged, 57,395 participants x 879 columns (877 variables + `SEQN` + `cycle`) |
| `data/manifest.csv` | Rows, columns and links of the 100 raw files |
| `download_nhanes.py` | Downloads the raw `.xpt` files from CDC and builds the merged tables |
| `validate_nhanes.py` | Checks the data against the CDC codebooks |

```python
import pandas as pd
df = pd.read_csv("data/merged/nhanes_2011_2023_pooled.csv.gz", low_memory=False)
```

## Releases

| Release | File names | Note |
|---|---|---|
| 2011-2012 | `DEMO_G`, `GHB_G`, ... | |
| 2013-2014 | `DEMO_H`, ... | |
| 2015-2016 | `DEMO_I`, ... | |
| 2017-Mar 2020 | `P_DEMO`, `P_GHB`, ... | Pre-pandemic files, `P_` prefix |
| 2021-2023 | `DEMO_L`, ... | Aug 2021-Aug 2023 |

## Files per release

| Code | Component | Content |
|---|---|---|
| `DEMO` | Demographics | Age, sex, race, education, income-to-poverty ratio, survey weights |
| `BMX` | Examination | Weight, height, BMI, waist |
| `BPX` / `BPXO` | Examination | Blood pressure, manual until 2016 (`BPX`), oscillometric from 2017 (`BPXO`) |
| `GHB` | Laboratory | HbA1c |
| `GLU` | Laboratory | Fasting glucose (fasting subsample only) |
| `TCHOL` | Laboratory | Total cholesterol |
| `BIOPRO` | Laboratory | Serum creatinine, BUN, liver enzymes, electrolytes |
| `ALB_CR` | Laboratory | Urine albumin and creatinine (ACR) |
| `DIQ` | Questionnaire | Diagnosed diabetes |
| `KIQ_U` | Questionnaire | Told of weak/failing kidneys |
| `BPQ` | Questionnaire | Diagnosed high blood pressure and cholesterol |
| `MCQ` | Questionnaire | Heart disease, cancer, family history of diabetes (not in 2021-23) |
| `SMQ` | Questionnaire | Smoking |
| `PAQ` | Questionnaire | Physical activity (changed in 2021-23) |
| `ALQ` | Questionnaire | Alcohol (changed in 2017) |
| `SLQ` | Questionnaire | Sleep |
| `DPQ` | Questionnaire | Depression (PHQ-9) |
| `DBQ` | Questionnaire | Diet behavior |
| `WHQ` | Questionnaire | Weight history |
| `DR1TOT` | Dietary | 24-hour dietary recall totals |

20 files per release, 100 in total. Variable descriptions are on each file's doc page (same URL as the `.xpt` but ending in `.htm`), e.g. https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/GHB_L.htm

## Notes

- `SEQN` is the participant ID and the merge key. It is unique across all releases.
- Not every participant is in every file (lab files only have examined people, `GLU` only the fasting subsample), so all files are left-joined onto `DEMO`.
- Refused / don't know answers are coded as 7/9 in one-digit questions, 77/99 in two-digit ones, 777/999 in three-digit ones, and so on. They should be set to `NaN`, but check the doc page first: in count questions 7 or 9 can be a real answer (e.g. `ALQ130` = 7 drinks, where refused is 777). A few questions also use codes such as 5555 ("more than 21") or 6666 ("provider did not specify").
- Some questions are only asked depending on an earlier answer (e.g. `SMQ040` only if `SMQ020` = yes). Blanks there are not missing data.
- XPT files store some zeros as `5.397605e-79`. The download script converts them to 0.
- Survey weights (`WTMEC2YR`, `WTMECPRP` in 2017-20) are only needed for U.S. population estimates. Our statistics are unweighted.

## Validation

`python validate_nhanes.py --data data` (run `download_nhanes.py` first):

1. Compares all 3,007 variables with the counts in the CDC codebooks
2. Checks that no participant is lost or duplicated in the merge
3. Checks that the CSV / `.csv.gz` files match the binary copies
4. Checks that the zero values are fixed
5. Checks the 30 variables with no published counts (`BMX_G`, `ALB_CR_G`) by recomputing them, e.g. BMI = weight / height²

The only mismatch is 3 cigarette brand variables in `SMQ_G` (tar, nicotine, CO), where CDC's own data file and codebook disagree (825 vs 966 values). We don't use them.

## Key numbers (adults 20+, unweighted)

| | Value |
|---|---|
| Participants | 57,395 |
| Adults 20+ | 34,089 (examined: 30,989) |
| Adults with HbA1c | 29,461 |
| Diabetes (HbA1c >= 6.5, FPG >= 126 or diagnosed) | 18.7%, of which 23.9% undiagnosed |
| Prediabetes (HbA1c 5.7-6.4) | 24.2% |
| CKD (eGFR < 60 or ACR >= 30) | 17.5%, of which 86.5% unaware |
| Mean age / female | 50.7 (SD 17.8) / 52.4% |

## Citation

Centers for Disease Control and Prevention (CDC), National Center for Health Statistics (NCHS). National Health and Nutrition Examination Survey Data, 2011-2023. Hyattsville, MD: U.S. Department of Health and Human Services. https://wwwn.cdc.gov/nchs/nhanes/ (accessed 6 October 2026).
