"""Replay Prince William County's 2024–25 native source/cohort evidence; never fit or import."""
import argparse
import ast
import types
import sys
from collections import Counter, defaultdict
import csv
from datetime import date, datetime
import hashlib
import io
import json
from pathlib import Path
import re
import statistics
import subprocess
import zipfile

import prepare_virginia as virginia

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'data/source/prince-william-district-audit.json'
LEA, NATIVE_LEA = '5103130', 'VA-075'
YEAR, ACADEMIC_YEAR = 2025, '2024-2025'
OPERATIONAL = {'1', '3', '4', '5', '8'}
GRADES = ['PK', 'KG'] + [str(g) for g in range(1, 14)] + ['UG', 'AE']
STATE_EXTRACT_SHA = 'fff223450f4a03d1763e8704d7b2b95cd67fde27213e67582c457de24febfccc'
RAW_INPUT_SHA = 'c9244a3481e39dbfc9d05afe5b228ab720f80f66a02fe2d0a71f19569e2f1b90'
CCD_SOURCES = {
    'ccd_directory_2025': dict(path='data/raw/ccd_sch_029_2425_w_1a_073025.zip', url='https://nces.ed.gov/ccd/Data/zip/ccd_sch_029_2425_w_1a_073025.zip', bytes=13352819, sha256='39326da788aa322353d20ceaf8ad4baed26272502cd05b066cf6c594988b21ab'),
    'ccd_membership_2025': dict(path='data/raw/ccd_sch_052_2425_l_1a_073025.zip', url='https://nces.ed.gov/ccd/Data/zip/ccd_sch_052_2425_l_1a_073025.zip', bytes=212696691, sha256='4a7f660c5fc5eaae488dd02fd43498f349fc828b227edd0970d5b6995ead4d4d'),
    'ccd_lunch_2025': dict(path='data/raw/ccd_sch_033_2425_l_2a_073025.zip', url='https://nces.ed.gov/ccd/Data/zip/ccd_sch_033_2425_l_2a_073025.zip', bytes=14029439, sha256='97bda749e778ee74cb731d181bbcdaf0f9c6cd6edf94cb31518a5bbeab411dd6'),
    'ccd_state_notes_2025': dict(path='data/raw/SY_2024-25_CCD_Final_2a_Data_Notes.xlsx', url='https://nces.ed.gov/ccd/xls/SY_2024-25_CCD_Final_2a_Data_Notes.xlsx', bytes=210984, sha256='6476b6b28b700389e261b87377d9cd249935503d53b5919fe1b7ef8b1052d1a7'),
}
CCD_SOURCES.update({'ccd_lea_directory_2025': {'path': 'data/raw/ccd_lea_029_2425_w_1a_073025.zip', 'url': 'https://nces.ed.gov/ccd/Data/zip/ccd_lea_029_2425_w_1a_073025.zip', 'bytes': 2830266, 'sha256': '2745169e4bc7cd53adff179830c3d4b9bb035ac79580ecea01ef389a161936a9'}, 'ccd_lea_membership_2025': {'path': 'data/raw/ccd_lea_052_2425_l_1a_073025.zip', 'url': 'https://nces.ed.gov/ccd/Data/zip/ccd_lea_052_2425_l_1a_073025.zip', 'bytes': 68497561, 'sha256': '501d72720a01c26e0e041cd3b1aa6653d0a94725ba0a1e85c42c4f183bc627ba'}, 'vdoe_standards_2025': {'path': 'data/build/prince-william-source-implementation/originals/standards-2025.html', 'url': 'https://content.govdelivery.com/accounts/VADOE/bulletins/3dc0d1d', 'bytes': 256526, 'sha256': '8d5ec389b1f1ae7a3293cacbb3c30b01aabfb55ad3f33669fc78e1dfb63d04af'}})

POLICY = {
    'roster': 'Complete exact 2024–25 CCD LEA 5103130 / VA-075 directory, including all statuses, complete retained total/grade membership and lunch rows. Missing native school profiles remain explicit holds; names never join.',
    'identity': 'CCD ST_SCHID is VA-075- plus the already complete seven-digit native division/school key. Remove only that exact prefix and cross-check division 75 and the native school number from the same official profile. Never prepend division again, match names, or infer missing profiles.',
    'native_populations': 'Reuse the audited Virginia 2024–25 enrolled-grade contract: positive grades 3–8 only, high-only, and mixed grade 3–8 plus grades 9–12 are separate prospective populations. Positive unrecognized grades remain unclassified. Offered-versus-enrolled and strict CCD offered intersections are completeness diagnostics, never new population filters.',
    'income': virginia.ECON_DEFINITION,
    'income_reconciliation': 'Use native same-profile All Students and ED counts only when ED and non-ED exactly sum to All Students and every year-matched grade subtotal and total reconcile. Every required count and published ED percentage must be unsuppressed. Retain stale display percentages; never infer suppressed counts or replace missing native status with CCD direct certification.',
    'assessment': 'Native School Quality profile subject option 0, All Students subgroup 5, 2024-2025 Mathematics or English Reading Passed table/chart values. SOL plus VAAP; proficient plus advanced. Direct whole-subject totals only; no grade/course averaging. Retain every displayed year and raw performance category, but spring 2025 new 2023 mathematics and 2024 English standards exclude older years from the proposed snapshot.',
    'definition_urls': [virginia.PROFILE_PAGE, virginia.DOWNLOAD_PAGE, virginia.GLOSSARY, virginia.STANDARDS],
    'types': 'Retain all authoritative CCD charter/type flags and current native category labels. Current labels, names, offered grades, selective admissions and fit quality never filter the native source populations. This extract does not establish admissions classifications or virtual status.',
    'attribution': 'Retain exact named CCD Data Notes program identities and original explanations. Virginia NOGRADES centers report no own membership; source notes say their pupils are enrolled in a public school within the district, without identifying receiving schools. No allocation, zero imputation or inference of nonlisted attribution coverage is allowed.',
    'counts': 'No verified exact valid-score denominator or scored-school minimum. Enrollment, ED counts, CCD membership, portal Record Count, and participation never substitute for tested counts. Every verified denominator, sampling variance and interval stays unavailable for every prospective model.',
    'combined': 'Equal mean of eligible Math and ELA native pass percentages, not the fraction proficient in both.',
    'approval': 'Source/cohort audit only: status audit_pending, scope source_cohort_audit_only; both historical approvals false. Separate numerical and normalized/canonical/browser gates are required; no fits are produced.',
}
PLANNING = dict(source='data/source/district-comparison-candidates.json',operational_roster=98,enrollment=90242,potential_ES=82,potential_HS=8,explanation='Discovery only; native same-year enrollment independently determines populations, never names, planning cohort counts or offered-grade diagnostics.')
STATE_CODE_SHA = '81bf8bb9373627d2e0e7148582b80be7d430c4958c997540618960a46ba4cf66'
ORIGINAL_SCHEMA_SHA = '5b8e084c79c8b04cb8bb0bc4f26e55a0e4f581bf18cbcab8fbf2d093454bdc95'
DEFINITION_INPUT_SHA = 'd93f41c0866a3f2bf8656df7de35368847b100eb09f3d63368a0146bbf259c26'
ORIGINAL_IDENTITY_SHA = 'bc907ea9cf4ddedabfc975bb278294b7888e41f54ca6cc039b9cc83040d5c79b'
POLICY_SHA = '28d8a0f24bc49292ed6323782fe8ff983074ef45163ed76b38da0d8a667d92e6'
RUNTIME_CONTRACT_SHA = '144b32c522661fa1de3801a4a6cc24cd5f256c6134178baa5dd1fa22489bb16f'
ORIGINAL_INVENTORIES = {'directory': 99, 'membership': 755, 'lunch': 475, 'lea_directory': 1, 'lea_membership': 16, 'native_profiles': 95}
ORIGINAL_METADATA = {'directory': '4624256613fe8c9a2c72969c47c8b1f31320340fa1d3a2cb8c7efa4e709b4c3b', 'membership': 'dc4211ce565c2d1c203c23e25154a06a0c9ec04993acd90e55916ce75170a140', 'lunch': 'f0d9aaebabab954f22812dd2ce0fd54850788f1ff6d8199207760c6e630a1dce', 'lea_directory': '7700061b36b776e309ab7baab90f350c3a908d1d4bf619e0c4c77cb889012ac0', 'lea_membership': '4a9bbda3bb0b215e4b87ee133354de6d54a280c379de6d1ba57c484954ea0db2', 'native_profiles': '04c9c93c5829e44445aea9aff7a238402fc6034f3c6257730f3183afa21bd573'}



def reported_count(row):
    if row is None or row['DMS_FLAG']!='Reported':return None
    value=row['STUDENT_COUNT']
    if type(value)is not str:raise ValueError('Reported original CCD counts retain strings')
    return int(value)if re.fullmatch(r'\d+',value)else None


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def native_cell(value):
    return {'cell_type': type(value).__name__, 'iso8601': value.isoformat()} if isinstance(value, (datetime, date)) else value


def native_definition_fragments(markup):
    patterns = {
        'assessment_scope': r'The annual pass rate data reported on the Assessment tab includes[^<]*\.',
        'reading_population': r'This chart displays the percentage of students passing state reading tests\..*?</div>',
        'math_population': r'This chart displays the percentage of students passing state mathematics tests\..*?</div>',
        'fall_membership': r'title="Schools report annually on the number of students enrolled on September 30\..*?"',
        'individual_economic_status': r'A student is reported as economically disadvantaged.*?</ul>',
    }
    fragments = []
    for label, pattern in patterns.items():
        matches = list(re.finditer(pattern, markup, re.S))
        if len(matches) != 1:
            raise ValueError('Native school profile lacks unique original definition: ' + label)
        match = matches[0]
        fragments.append(dict(label=label, source_line=markup[:match.start()].count('\n') + 1, raw_markup=match.group()))
    return fragments


def code_contract(code):
    def constant(value):
        if isinstance(value, types.CodeType): return code_contract(value)
        if isinstance(value, tuple): return ['tuple', [constant(v) for v in value]]
        if isinstance(value, frozenset): return ['frozenset', sorted((constant(v) for v in value), key=repr)]
        if isinstance(value, slice): return ['slice', constant(value.start), constant(value.stop), constant(value.step)]
        if isinstance(value, bytes): return ['bytes', value.hex()]
        if value is Ellipsis: return ['ellipsis']
        return [type(value).__name__, value]
    return dict(argcount=code.co_argcount, posonly=code.co_posonlyargcount, kwonly=code.co_kwonlyargcount,
        names=list(code.co_names), varnames=list(code.co_varnames), freevars=list(code.co_freevars),
        cellvars=list(code.co_cellvars), flags=code.co_flags, bytecode=code.co_code.hex(), constants=[constant(v) for v in code.co_consts])

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()


def original_identity_fingerprint(inputs):
    return fingerprint({table:[dict(source_row=e['source_row'],identity={k:e['raw'].get(k)for k in ['SCHOOL_YEAR','ST','LEAID','ST_LEAID','NCESSCH','ST_SCHID','GRADE','TOTAL_INDICATOR','DMS_FLAG']})for e in inputs[table]['records']]for table in ['directory','membership','lunch','lea_directory','lea_membership']}|{'native_profiles':[dict(school_id=e['school_id'],source=e['source'],source_row=e['source_row'],division=e['raw']['division_number'],school=e['raw']['school_number'])for e in inputs['native_profiles']['records']]})


def semantic_sources():
    names=['derive','validate','extract_raw_inputs','sha','expected_sources','require_current_sources','load_virginia','reported_count','ccd_identity','offered_evidence','native_grade_evidence','income_evidence','subjects_evidence','summarize','native_definition_fragments','validate_original_inputs','original_identity_fingerprint']
    text=Path(__file__).read_text();tree=ast.parse(text);nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in names}
    if set(nodes)!=set(names):raise ValueError('Complete Prince William scientific declarations required')
    return {n:ast.get_source_segment(text,nodes[n])for n in names}


def runtime_contract():
    return dict(lea=LEA,native_lea=NATIVE_LEA,year=YEAR,academic_year=ACADEMIC_YEAR,operational=sorted(OPERATIONAL),grades=GRADES,policy=POLICY,sources=CCD_SOURCES,planning=PLANNING,
        raw=RAW_INPUT_SHA,schema=ORIGINAL_SCHEMA_SHA,definitions=DEFINITION_INPUT_SHA,identity=ORIGINAL_IDENTITY_SHA,secondary=STATE_EXTRACT_SHA,state_code=STATE_CODE_SHA,inventories=ORIGINAL_INVENTORIES,metadata=ORIGINAL_METADATA,
        native_ECON_definition=virginia.ECON_DEFINITION,native_subject_bands=virginia.BANDS,native_year=virginia.YEAR,native_academic_year=virginia.ACADEMIC_YEAR,semantic_sources=semantic_sources())


def require_runtime_contract():
    if POLICY_SHA!='28d8a0f24bc49292ed6323782fe8ff983074ef45163ed76b38da0d8a667d92e6' or RUNTIME_CONTRACT_SHA!='144b32c522661fa1de3801a4a6cc24cd5f256c6134178baa5dd1fa22489bb16f' or fingerprint(POLICY)!='28d8a0f24bc49292ed6323782fe8ff983074ef45163ed76b38da0d8a667d92e6' or fingerprint(runtime_contract())!='144b32c522661fa1de3801a4a6cc24cd5f256c6134178baa5dd1fa22489bb16f':raise ValueError('Prince William immutable source policy/raw/schema/definition/identity/runtime contract changed')
    if sha(virginia.__file__)!=STATE_CODE_SHA:raise ValueError('Pinned Virginia scientific parser changed')
    for module,names in [(sys.modules[__name__],list(semantic_sources())),(virginia,['number','school_id','income_values','band_for','assessment_value','parse_profile','native_json','table_rows'])]:
        compiled=compile(Path(module.__file__).read_text(),str(module.__file__),'exec',dont_inherit=True);reference={c.co_name:c for c in compiled.co_consts if isinstance(c,types.CodeType)}
        for name in names:
            actual=getattr(module,name)
            if not isinstance(actual,types.FunctionType)or code_contract(actual.__code__)!=code_contract(reference[name]):raise ValueError('Current source scientific helper changed: '+name)


def require_current_sources(payload):
    require_runtime_contract()
    for name,source in expected_sources(payload).items():
        path=ROOT/source['path']
        if 'bytes'in source and path.stat().st_size!=source['bytes']:raise ValueError('Whole original source size changed: '+name)
        if sha(path)!=source['sha256']:raise ValueError('Whole original current source fingerprint changed: '+name)


def validate_original_inputs(inputs):
    tables=['directory','membership','lunch','lea_directory','lea_membership']
    metadata={t:{k:v for k,v in inputs[t].items()if k!='records'}for t in tables}|{'native_profiles':{k:v for k,v in inputs['native_profiles'].items()if k!='records'}}
    if fingerprint(metadata)!=ORIGINAL_SCHEMA_SHA or fingerprint(inputs['definitions'])!=DEFINITION_INPUT_SHA or original_identity_fingerprint(inputs)!=ORIGINAL_IDENTITY_SHA:raise ValueError('Original strict schemas/definitions/identities changed')
    for table in tables:
        section=inputs[table]
        if len(section['records'])!=ORIGINAL_INVENTORIES[table]or fingerprint(metadata[table])!=ORIGINAL_METADATA[table]or type(section['header_source_row'])is not int or section['header_source_row']!=1 or len(set(section['header']))!=len(section['header']):raise ValueError('Complete original header/inventory mismatch')
        previous=1
        for e in section['records']:
            if type(e['source_row'])is not int or e['source_row']<=previous or type(e['raw'])is not dict or set(e['raw'])!=set(section['header'])or any(type(v)is not str for v in e['raw'].values()):raise ValueError('Strict original CSV row/field types required')
            previous=e['source_row']
    for entry in inputs['native_profiles']['records']:
        if type(entry['source_row'])is not int or entry['source_row']<=0 or type(entry['school_id'])is not str:raise ValueError('Strict native profile source references required')
    for sheet in inputs['definitions']['complete_workbook_worksheets']:
        if type(sheet['worksheet'])is not str:raise ValueError('Original CCD worksheet required')
        for i,row in enumerate(sheet['rows'],1):
            if type(row['source_row'])is not int or row['source_row']!=i or type(row['raw'])is not list:raise ValueError('Strict original CCD definition references required')
    for profile in inputs['definitions']['original_native_profile_definitions']:
        if len(profile['fragments'])!=5:raise ValueError('All five native population/income definition fragments required')
        for f in profile['fragments']:
            if type(f['source_line'])is not int or f['source_line']<=0 or type(f['raw_markup'])is not str:raise ValueError('Strict native definition line references required')
    for i,line in enumerate(inputs['definitions']['standards_2025']['lines'],1):
        if type(line['source_line'])is not int or line['source_line']!=i or type(line['html'])is not str:raise ValueError('Original standards bulletin line references required')
    for field in ['directory_source_row','membership_source_row','enrollment','school_directory_operational_count']:
        if type(inputs['planning']['record'][field])is not int or inputs['planning']['record'][field]<=0:raise ValueError('Planning row/count strict integer required')
    lea=inputs['lea_directory']['records']
    if len(lea)!=1 or any(e['raw']['LEAID']!=LEA or e['raw']['ST_LEAID']!=NATIVE_LEA or e['raw']['SCHOOL_YEAR']!=ACADEMIC_YEAR for t in ['lea_directory','lea_membership']for e in inputs[t]['records']):raise ValueError('Original exact same-year LEA records required')
    total=[e for e in inputs['lea_membership']['records']if e['raw']['TOTAL_INDICATOR']=='Education Unit Total']
    if len(total)!=1 or reported_count(total[0]['raw'])!=PLANNING['enrollment']:raise ValueError('Exact primary LEA total differs from planning')


def load_virginia(path=virginia.EXTRACT):
    require_runtime_contract()
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != STATE_EXTRACT_SHA:
        raise ValueError('Complete committed Virginia source fingerprint changed; fresh source audit required')
    payload = json.loads(content)
    if (payload.get('schema_version'), payload.get('state'), payload.get('year'), payload.get('academic_year')) != (1, 'VA', YEAR, ACADEMIC_YEAR):
        raise ValueError('Virginia source identity/year mismatch')
    seen = set()
    for entry in payload['profiles']:
        key = virginia.school_id(entry['raw'])
        if key != entry['school_id'] or key in seen or entry['source'] != 'va-profile-' + key or entry['source'] not in payload['sources']:
            raise ValueError('Invalid/duplicate native Virginia profile identity')
        seen.add(key)
        virginia.income_values(entry['raw']); virginia.band_for(entry['raw'])
        for subject in ['math', 'reading']:
            virginia.assessment_value(entry['raw'], subject)
    if len(seen) != 1812 or payload['inventory']['total_schools'] != 1812:
        raise ValueError('Virginia complete native inventory changed')
    return payload


def ccd_identity(raw, *, directory=False):
    if (raw.get('SCHOOL_YEAR') != ACADEMIC_YEAR or raw.get('ST') != 'VA' or raw.get('FIPST')!='51' or raw.get('STATENAME')!='VIRGINIA'
            or raw.get('LEAID') != LEA or raw.get('ST_LEAID') != NATIVE_LEA
            or not re.fullmatch(LEA + r'\d{5}', raw.get('NCESSCH', ''))
            or not re.fullmatch(r'VA-075-075\d{4}', raw.get('ST_SCHID', ''))):
        raise ValueError('Prince William requires exact same-year NCES and native CCD identities')
    if directory and raw.get('UPDATED_STATUS') not in {'1', '2', '3', '4', '5', '6', '7', '8'}:
        raise ValueError('Unrecognized native CCD school status')
    return raw['ST_SCHID'][len(NATIVE_LEA) + 1:]


def offered_evidence(raw):
    flags = {g: raw.get('G_' + g + '_OFFERED') for g in GRADES}
    complete = raw.get('IGOFFERED') == 'As reported' and raw.get('NOGRADES') == 'No' and all(v in {'Yes', 'No'} for v in flags.values())
    offered = [g for g, value in flags.items() if value == 'Yes']
    lower, high = any(str(g) in offered for g in range(3, 9)), any(str(g) in offered for g in range(9, 13))
    no_grades = raw.get('NOGRADES') == 'Yes' and all(v == 'No' for v in flags.values())
    band = ('no_offered_grades' if no_grades else 'uncertain' if not complete else 'other' if '13' in offered or 'AE' in offered or 'UG' in offered
            else 'mixed' if lower and high else 'grade' if lower else 'high' if high else 'primary')
    return dict(flags=flags, complete_reported_flags=complete, no_reported_grades=no_grades, offered=offered,
                strict_offered_band=band, low=raw.get('GSLO'), high=raw.get('GSHI'), level=raw.get('LEVEL'))


def native_grade_evidence(raw):
    table = raw['grade_table']; index = table['years'].index(ACADEMIC_YEAR)
    values = [dict(label=r['label'], raw_count=r['values'][index], reported_count=virginia.number(r['values'][index], integral=True)) for r in table['rows']]
    known = {'Pre-Kindergarten', 'Pre-kindergarten', 'Preschool', 'Pre-K', 'Kindergarten'}
    unknown = [r['label'] for r in values if r['label'] != 'Total Enrollment' and r['reported_count'] not in {None, 0}
               and r['label'] not in known and not re.fullmatch(r'Grade (?:[1-9]|1[0-2])', r['label'])]
    band = virginia.band_for(raw)
    reason = ('Positive native grade outside classified PK–12: ' + ', '.join(unknown) if unknown
              else 'No classified positive native grade 3–8 or high-school enrollment' if band is None else None)
    return dict(year=YEAR, academic_year=ACADEMIC_YEAR, native_band=band, native_grade_values=values,
                positive_unrecognized_grades=unknown, missing_or_suppressed_grades=[r['label'] for r in values if r['reported_count'] is None],
                native_scope_exclusion=reason)


def income_evidence(raw):
    total, low, pct = virginia.income_values(raw)
    groups = raw['enrollment_subgroups']; display = virginia.number(groups.get('3', {}).get('pct'))
    grade = native_grade_evidence(raw)
    reason = None
    if pct is None:
        if total in {None, 0}: reason = 'Native All Students count missing, suppressed or zero'
        elif virginia.number(groups.get('3', {}).get('cnt'), integral=True) is None: reason = 'Native individual ED count missing or suppressed'
        elif display is None: reason = 'Native ED display percentage missing or suppressed'
        elif virginia.number(groups.get('18', {}).get('cnt'), integral=True) is None: reason = 'Native non-ED count missing or suppressed'
        elif grade['missing_or_suppressed_grades']: reason = 'At least one native same-year grade count is missing or suppressed'
        else: reason = 'Native ED/non-ED or complete grade counts do not reconcile to All Students'
    return dict(year=YEAR, definition=virginia.ECON_DEFINITION, reported_all_students=total, verified_ed_count=low,
                published_ed_percentage=display, percentage=pct,
                stale_display_percentage=pct is not None and abs(display - pct) > .00051,
                exclusion=reason, source='Native same-year economic-status subgroups; CCD lunch is retained supplemental evidence only')


def subjects_evidence(raw, income, operational=True):
    band = virginia.band_for(raw); values = {}
    for subject in ['math', 'reading']:
        native = virginia.assessment_value(raw, subject)
        reason = ('CCD school is not operational in the same year' if not operational else
                  native_grade_evidence(raw)['native_scope_exclusion'] or income['exclusion'] or
                  ('Native schoolwide All Students pass rate suppressed or not reported' if native is None else None))
        values[subject] = dict(applicable=operational and band is not None, native_rate=native,
                               raw_rate=raw['assessments'][subject]['school_values'][raw['assessments'][subject]['years'].index(ACADEMIC_YEAR)],
                               exclusion=reason, usable=reason is None, valid_scores=None, sampling_variance=None,
                               sampling_interval_available=False)
    usable = all(r['usable'] for r in values.values())
    values['combined'] = dict(applicable=operational and band is not None, native_rate=(values['math']['native_rate'] + values['reading']['native_rate']) / 2 if usable else None,
        usable=usable, exclusion='; '.join(s + ': ' + r['exclusion'] for s, r in values.items() if r['exclusion']) or None,
        valid_scores=None, sampling_variance=None, sampling_interval_available=False, definition=POLICY['combined'])
    return values


def summarize(links, band):
    selected = [r for r in links if r['native_profile_present'] and r['native_grade']['native_band'] == band and r['operational']]
    subjects = {}
    for subject in ['math', 'reading', 'combined']:
        members = [r for r in selected if r['subjects'][subject]['usable']]
        incomes = [r['income']['percentage'] for r in members]
        subjects[subject] = dict(applicable=sum(r['subjects'][subject]['applicable'] for r in selected), usable=len(members), eligible_school_ids=[r['school_id'] for r in members],
            eligible_ncessch=[r['ncessch'] for r in members], prospective_30_school_floor_met=len(members) >= 30,
            exclusions=dict(sorted(Counter(r['subjects'][subject]['exclusion'] for r in selected if not r['subjects'][subject]['usable']).items())),
            verified_valid_score_counts=0, model_sampling_intervals_available=False,
            income=dict(minimum=min(incomes) if incomes else None, maximum=max(incomes) if incomes else None,
                        distinct=len(set(incomes)), sample_standard_deviation=statistics.stdev(incomes) if len(incomes) > 1 else None))
    return dict(profiles=len(selected), school_ids=[r['school_id'] for r in selected], membership_basis=POLICY['native_populations'], subjects=subjects,
                strict_offered_intersection=[r['school_id'] for r in selected if r['offered']['strict_offered_band'] == band],
                offered_band_differences=[dict(school_id=r['school_id'], native_band=band, strict_offered_band=r['offered']['strict_offered_band']) for r in selected if r['offered']['strict_offered_band'] != band])


def expected_sources(payload):
    sources = dict(CCD_SOURCES)
    sources['virginia_extract_2025'] = dict(path='data/source/virginia.json', url=virginia.PROFILE_PAGE, sha256=STATE_EXTRACT_SHA)
    sources.update({e['source']: payload['sources'][e['source']] for e in payload['profiles'] if int(e['raw']['division_number']) == 75})
    return sources


def derive(document, payload=None):
    verified=load_virginia()
    if payload is not None and fingerprint(payload)!=fingerprint(verified):raise ValueError('Caller state payload differs from current complete source')
    payload=verified
    if (type(document.get('schema_version')) is not int or document.get('schema_version') != 1
            or document.get('state') != 'VA' or type(document.get('year')) is not int or document.get('year') != YEAR
            or document.get('academic_year') != ACADEMIC_YEAR or document.get('nces_lea_id') != LEA or document.get('native_lea_id') != NATIVE_LEA
            or document.get('status') != 'audit_pending' or document.get('scope') != 'source_cohort_audit_only'
            or document.get('approved_for_source') is not False or document.get('approved_for_modeling') is not False
            or fingerprint(document.get('sources')) != fingerprint(expected_sources(payload))
            or fingerprint(document.get('policy')) != fingerprint(POLICY) or fingerprint(document.get('planning')) != fingerprint(PLANNING)
            or document.get('state_extract') != dict(path='data/source/virginia.json', sha256=STATE_EXTRACT_SHA)):
        raise ValueError('Prince William source-only audit identity/provenance/policy changed')
    inputs = document['raw_inputs']
    if fingerprint(inputs) != RAW_INPUT_SHA:
        raise ValueError('Retained full original Prince William source records/headers/references changed')
    require_current_sources(payload)
    validate_original_inputs(inputs)
    profiles = {e['school_id']: e for e in payload['profiles'] if int(e['raw']['division_number']) == 75}
    if fingerprint(inputs['native_profiles']['records']) != fingerprint([profiles[k] for k in sorted(profiles)]):
        raise ValueError('Native Prince William subset differs from complete Virginia source')
    if inputs['native_profiles']['source_inventory'] != payload['inventory']:
        raise ValueError('Native statewide inventory provenance changed')
    directory, ncids, seen_rows = {}, {}, set()
    for entry in inputs['directory']['records']:
        raw = entry['raw']; key = ccd_identity(raw, directory=True)
        if key in directory or raw['NCESSCH'] in ncids or entry['source_row'] in seen_rows or type(entry['source_row']) is not int or entry['source_row'] < 2:
            raise ValueError('Duplicate/invalid original CCD directory identity or row')
        directory[key] = entry; ncids[raw['NCESSCH']] = key; seen_rows.add(entry['source_row'])
    totals, grades, lunch = {}, defaultdict(dict), defaultdict(list)
    for label in ['membership', 'lunch']:
        rows = set()
        for entry in inputs[label]['records']:
            raw = entry['raw']; key = ccd_identity(raw)
            if (key not in directory or raw['NCESSCH'] != directory[key]['raw']['NCESSCH']
                    or entry['source_row'] in rows or type(entry['source_row']) is not int or entry['source_row'] < 2):
                raise ValueError('Original CCD count row has invalid/duplicate identity/reference')
            rows.add(entry['source_row']); reported_count(raw)
            if label == 'lunch': lunch[key].append(entry)
            elif raw['TOTAL_INDICATOR'] == 'Education Unit Total':
                if key in totals: raise ValueError('Duplicate CCD membership total')
                totals[key] = entry
            elif raw['TOTAL_INDICATOR'] == 'Subtotal 4 - By Grade':
                if raw['GRADE'] in grades[key]: raise ValueError('Duplicate CCD membership grade')
                grades[key][raw['GRADE']] = entry
            else: raise ValueError('Unexpected CCD membership population')
    if not set(totals) <= set(directory) or not set(profiles) <= set(directory):
        raise ValueError('Directory/member/native profile coverage no longer reconciles')
    links = []
    for key, entry in sorted(directory.items()):
        raw = entry['raw']; native = profiles.get(key); operational = raw['UPDATED_STATUS'] in OPERATIONAL
        total_entry = totals.get(key)
        total = reported_count(None if total_entry is None else total_entry['raw'])
        grade_values = [dict(label=g, source_row=e['source_row'], raw_count=e['raw']['STUDENT_COUNT'], flag=e['raw']['DMS_FLAG'], reported_count=reported_count(e['raw'])) for g, e in sorted(grades[key].items())]
        link = dict(school_id=key, ncessch=raw['NCESSCH'], native_school_id=raw['ST_SCHID'], directory_source_row=entry['source_row'],
            operational=operational, name=raw['SCH_NAME'], native_profile_present=native is not None,
            ccd_flags=dict(status=raw['UPDATED_STATUS_TEXT'], school_type=raw['SCH_TYPE_TEXT'], charter=raw['CHARTER_TEXT'], virtual_status=None),
            offered=offered_evidence(raw), ccd_membership=dict(present=total_entry is not None, total=total,
                raw_total=None if total_entry is None else total_entry['raw']['STUDENT_COUNT'], flag=None if total_entry is None else total_entry['raw']['DMS_FLAG'],
                total_source_row=None if total_entry is None else total_entry['source_row'], grade_values=grade_values,
                reported_grade_sum=sum(r['reported_count'] for r in grade_values) if grade_values and all(r['reported_count'] is not None for r in grade_values) else None),
            supplemental_ccd_lunch_source_rows=[e['source_row'] for e in lunch[key]],
            profile_exclusion=None if native else 'Exact CCD school has no profile in the complete audited native Virginia inventory; do not substitute CCD income/outcomes')
        if native:
            if virginia.school_id(native['raw']) != key or int(native['raw']['division_number']) != 75:
                raise ValueError('Native profile does not cross-check exact CCD code')
            link.update(native_source_id=native['source'], native_source_row=native['source_row'], native_grade=native_grade_evidence(native['raw']), income=income_evidence(native['raw']))
            link['subjects'] = subjects_evidence(native['raw'], link['income'], operational)
            link['membership_difference_native_minus_ccd'] = None if total is None or link['income']['reported_all_students'] is None else link['income']['reported_all_students'] - total
        else:
            link.update(native_source_id=None, native_source_row=None, native_grade=None, income=None,
                subjects={s: dict(applicable=False, usable=False, native_rate=None, exclusion=link['profile_exclusion'], valid_scores=None, sampling_variance=None, sampling_interval_available=False) for s in ['math', 'reading', 'combined']})
            link['membership_difference_native_minus_ccd'] = None
        links.append(link)
    cohorts = {band: summarize(links, band) for band in ['grade', 'high', 'mixed', None]}
    cohorts['unclassified'] = cohorts.pop(None)
    operative = [r for r in links if r['operational']]
    planning = inputs['planning']['record']
    if (planning['nces_lea_id'], planning['state'], planning['native_lea_id'], planning['enrollment'], planning['school_directory_operational_count'], planning['potential_cohorts']) != (LEA, 'VA', NATIVE_LEA, PLANNING['enrollment'], PLANNING['operational_roster'], {'ES': PLANNING['potential_ES'], 'HS': PLANNING['potential_HS']}):
        raise ValueError('Planning identity/count evidence changed')
    current_ids = {r['ncessch'] for r in operative}
    if any(not set(planning['potential_school_ids'][s]) <= current_ids for s in ['ES', 'HS']):
        raise ValueError('Discovery identities absent from exact operational roster')
    reconciled = dict(potential_school_ids=planning['potential_school_ids'], source='Discovery only, never membership approval',
        school_total_sum=sum(r['ccd_membership']['total'] for r in operative if r['ccd_membership']['total'] is not None),
        missing_or_nonreported_school_totals=[r['school_id'] for r in operative if r['ccd_membership']['total'] is None],
        native_grade_not_planning_ES=sorted(set(cohorts['grade']['school_ids']) - {ncids[n] for n in planning['potential_school_ids']['ES']}),
        planning_ES_not_native_grade=sorted({ncids[n] for n in planning['potential_school_ids']['ES']} - set(cohorts['grade']['school_ids'])))
    coverage = dict(directory_records=len(directory), operational_schools=len(operative), nonoperational_schools=len(links)-len(operative),
        operational_statuses=dict(sorted(Counter(r['ccd_flags']['status'] for r in operative).items())),
        operational_ccd_school_types=dict(sorted(Counter(r['ccd_flags']['school_type'] for r in operative).items())),
        operational_ccd_charter=dict(sorted(Counter(r['ccd_flags']['charter'] for r in operative).items())),
        operational_strict_offered_bands=dict(sorted(Counter(r['offered']['strict_offered_band'] for r in operative).items())),
        native_profiles=len(profiles), missing_native_profiles=len(directory)-len(profiles),
        native_grade_bands={k: v['profiles'] for k, v in cohorts.items()},
        income_unavailable=sum(r['native_profile_present'] and r['income']['percentage'] is None for r in links),
        stale_native_income_display_percentages=sum(r['native_profile_present'] and r['income']['stale_display_percentage'] for r in links),
        ccd_membership_schools=len(totals), ccd_membership_absent_schools=len(directory)-len(totals),
        native_membership_sum=sum(r['income']['reported_all_students'] for r in links if r['native_profile_present'] and r['income']['reported_all_students'] is not None),
        ccd_membership_sum_for_native_profiles=sum(r['ccd_membership']['total'] for r in links if r['native_profile_present'] and r['ccd_membership']['total'] is not None),
        native_ccd_membership_differences=sum(r['membership_difference_native_minus_ccd'] not in {None, 0} for r in links),
        raw_membership_rows=len(inputs['membership']['records']), raw_lunch_rows=len(inputs['lunch']['records']),
        verified_valid_score_counts=0, sampling_intervals_available=False)
    named_notes=[];nces_ids=set(ncids)
    for sheet in inputs['definitions']['complete_workbook_worksheets']:
        if sheet['worksheet']!='Data Notes':continue
        for e in sheet['rows']:
            r=e['raw']
            if len(r)<12:continue
            named={v.strip()for v in str(r[11]or '').split(',')}
            matches=sorted(nces_ids&named)
            if matches:named_notes.append(dict(source_id='ccd_state_notes_2025',worksheet=sheet['worksheet'],source_row=e['source_row'],rule_id=r[5],named_ncessch=matches,original_explanation=r[9]))
    return dict(coverage=coverage, roster_links=links, cohorts=cohorts,named_CCD_note_evidence=named_notes,nonlisted_attribution_coverage_certified=False,valid_score_floor_certified=False, planning_identity_reconciliation=reconciled,
        missing_native_profiles=[dict(school_id=r['school_id'], ncessch=r['ncessch'], name=r['name'], offered=r['offered'], ccd_membership=r['ccd_membership'], exclusion=r['profile_exclusion']) for r in links if not r['native_profile_present']],
        state_definition_evidence=inputs['definitions'], prospective_population='grade', hard_holds=[],
        release_holds={band:[f"{cohorts[band]['subjects']['combined']['usable']} prospective usable Combined schools; separate numerical/integration review required" ] for band in ['grade','high','mixed','unclassified']},
        coverage_notes=[
            'Native same-year enrolled grades define distinct lower/high/mixed/unclassified populations; complete CCD offered intersections are independent diagnostics, not extra input filters.',
            'Native ED/non-ED/All Students and every year-matched grade count/total must reconcile; masked grades, ED counts and percentages remain missing, never inferred.',
            'Whole-subject SOL/VAAP Passed rates retain original rounded categories and year labels. No valid-score denominator or interval is certified; Record Count, enrollment, ED and participation are not substitutes.',
            'Different native and CCD snapshots and all missing profiles/grade-offering disagreements remain explicit without assigning an administrative cause.',
            'No school-name/program/admissions/virtual attribution or absence of a named CCD note certifies nonlisted attribution coverage.'
        ])



def validate(document, payload=None):
    require_runtime_contract()
    payload = load_virginia() if payload is None else payload
    # Pin the complete extract, even when callers supply an in-memory payload.
    if fingerprint(payload) != fingerprint(load_virginia()):
        raise ValueError('Virginia in-memory source differs from pinned complete extract')
    expected = derive(document, payload)
    for key, value in expected.items():
        if fingerprint(document.get(key)) != fingerprint(value):
            raise ValueError('Prince William derived source evidence changed: ' + key)
    if 'models' in document or 'model_results' in document:
        raise ValueError('Source-only audit must not contain fits')
    return expected['coverage']


def original_CCD_table(label,source_id):
    path=ROOT/CCD_SOURCES[source_id]['path'];member=path.stem+'.csv'
    process=subprocess.Popen(['unzip','-p',str(path),member],stdout=subprocess.PIPE,text=True,encoding='utf-8-sig')
    records=[];omitted=[];cells=0;populations=Counter();digest=hashlib.sha256(b'[');total=0
    try:
        reader=csv.DictReader(process.stdout)
        for ordinal,row in enumerate(reader,2):
            if row['LEAID']!=LEA and row['ST_LEAID']!=NATIVE_LEA:continue
            total+=1;entry=dict(source_row=ordinal,raw=row)
            if label in {'directory','lea_directory','lunch'} or row['TOTAL_INDICATOR']in {'Education Unit Total','Subtotal 4 - By Grade'}:records.append(entry)
            else:
                if omitted:digest.update(b',')
                digest.update(json.dumps(entry,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
                fields=['SCHOOL_YEAR','ST','LEAID','ST_LEAID','ST_SCHID','NCESSCH','GRADE','RACE_ETHNICITY','SEX','TOTAL_INDICATOR','DMS_FLAG']
                omitted.append(dict(source_row=ordinal,identity_population={k:row[k]for k in fields if k in row}));cells+=len(row);populations[row.get('TOTAL_INDICATOR','not_applicable')]+=1
        if process.wait():raise ValueError('Original Prince William CCD stream failed')
        digest.update(b']')
        return dict(source_id=source_id,member=member,header_source_row=1,header=reader.fieldnames,records=records,complete_district_inventory=dict(original_district_rows=total,retained_rows=len(records),omitted_rows=len(omitted),omitted_source_ordinals=[e['source_row']for e in omitted],omitted_identity_population_inventory=omitted,omitted_typed_cells=cells,omitted_raw_ordinal_sha256=digest.hexdigest(),omitted_populations=dict(sorted(populations.items()))))
    finally:
        process.stdout.close()
        if process.poll()is None:process.terminate();process.wait()


def extract_raw_inputs(payload, membership_evidence=None):
    require_current_sources(payload)
    inputs={label:original_CCD_table(label,source) for label,source in [('directory','ccd_directory_2025'),('membership','ccd_membership_2025'),('lunch','ccd_lunch_2025'),('lea_directory','ccd_lea_directory_2025'),('lea_membership','ccd_lea_membership_2025')]}
    profiles=sorted([e for e in payload['profiles']if int(e['raw']['division_number'])==75],key=lambda e:e['school_id']);definitions=[]
    for entry in profiles:
        source=payload['sources'][entry['source']];path=ROOT/source['path'];markup=path.read_text()
        if hashlib.sha256(path.read_bytes()).hexdigest()!=source['sha256']or fingerprint(virginia.parse_profile(markup))!=fingerprint(entry['raw']):raise ValueError('Fresh original native HTML differs from pinned complete profile: '+entry['school_id'])
        definitions.append(dict(school_id=entry['school_id'],source_id=entry['source'],fragments=native_definition_fragments(markup)))
    inputs['native_profiles']=dict(selection='Every exact original native division75 profile from the complete1812-school inventory, retaining all displayed native years, grades, economic groups and original Passed performance categories.',source_inventory=payload['inventory'],records=profiles)
    import openpyxl
    workbook=openpyxl.load_workbook(ROOT/CCD_SOURCES['ccd_state_notes_2025']['path'],read_only=True,data_only=True)
    try:worksheets=[dict(worksheet=sheet.title,rows=[dict(source_row=i,raw=[native_cell(v)for v in row])for i,row in enumerate(sheet.iter_rows(values_only=True),1)])for sheet in workbook]
    finally:workbook.close()
    path=ROOT/CCD_SOURCES['vdoe_standards_2025']['path']
    inputs['definitions']=dict(source_id='ccd_state_notes_2025',complete_workbook_worksheets=worksheets,native_definition_source_ids=[e['source']for e in profiles],original_native_profile_definitions=definitions,
        native_profile_explanations='Original same-profile HTML definitions govern native September30 individual ED and SOL/VAAP whole-subject Passed; CCD notes/lunch are supplemental and never replace native income.',
        standards_2025=dict(source_id='vdoe_standards_2025',encoding='utf-8',lines=[dict(source_line=i,html=line)for i,line in enumerate(path.read_text().splitlines(),1)]))
    planning=json.loads((ROOT/PLANNING['source']).read_text());agency=next(a for a in planning['agencies']if a['nces_lea_id']==LEA)
    fields=['nces_lea_id','state','native_lea_id','enrollment','enrollment_flag','school_directory_operational_count','potential_cohorts','potential_school_ids','directory_raw','directory_source_row','membership_raw','membership_source_row']
    inputs['planning']=dict(source=PLANNING['source'],sources=planning['sources'],record={k:agency[k]for k in fields})
    return inputs


def extract(output=OUTPUT, membership_evidence=None):
    payload = load_virginia(); inputs = extract_raw_inputs(payload, membership_evidence)
    document = dict(schema_version=1, state='VA', year=YEAR, academic_year=ACADEMIC_YEAR, nces_lea_id=LEA, native_lea_id=NATIVE_LEA,
        status='audit_pending', scope='source_cohort_audit_only', approved_for_source=False, approved_for_modeling=False,
        sources=expected_sources(payload), policy=POLICY, planning=PLANNING, raw_inputs=inputs,
        state_extract=dict(path='data/source/virginia.json', sha256=STATE_EXTRACT_SHA))
    document.update(derive(document, payload)); validate(document, payload)
    Path(output).write_text(json.dumps(document, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n')
    return document['coverage']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract', action='store_true')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--membership-evidence', type=Path, help='Separately verified complete original district membership subset')
    args = parser.parse_args()
    result = extract(args.output, args.membership_evidence) if args.extract else validate(json.loads(args.output.read_text()))
    print(json.dumps(result, sort_keys=True))
