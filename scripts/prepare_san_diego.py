"""Normalized San Diego Unified Smarter Balanced comparison linked to immutable audits."""
import argparse
import ast
from collections import Counter
from contextlib import closing
import copy
import hashlib
import json
import re
from pathlib import Path
import types
import audit_san_diego as roster_audit
import audit_san_diego_models as model_audit
from database import ROOT, DEFAULT_DB, connect, definition_id
from state_snapshot import prepare_snapshot
DATASET = 'ca-san-diego-2025'
EXTRACT = ROOT/'data/source/san-diego.json'
OUTPUT = ROOT/'data/san-diego'
NUMERICAL_SHA = '132b913f6fefd68a48ed2fc8980d8c03beb5b1aef170d77a68a3de4a62482b32'
NUMERICAL_BYTES = 2168552
NUMERICAL_CODE_SHA = 'f0d70bbf82fff44d8f7487e8813769df002cb48bb4f151c74caf0dadccfe07fd'
NUMERICAL_TESTS_SHA = '361cca41f1a849841917869fa0ec0034368af51fe65c64c5c941e2ac0a7a7fc4'
NUMERICAL_POLICY_SHA = '4e3d2efb762a868000a76fdd17972b9372483f21f33fd5d7003e66041f1f4039'
PROJECT_SOURCE = 'https://github.com/robot-assisted-projects/FRPL-RMA/blob/expansion/all-states/'
EXPECTED_N = {'math':141,'reading':141,'combined':141}
ASSESSMENT = model_audit.ASSESSMENT
STANDARD = model_audit.STANDARD
MODEL_SCOPE = 'San Diego Unified independent 2024–25 grade-school district models use exact NCES0634320 and nativeCA-3768338/CDS3768338 identities. All143 agreeing lower CCD/native profiles remain searchable; complete expected-grade score evidence supports141 Math,141 ELA and141 independently fitted Combined members. Porter and Nipaquay retain missing-component exclusions; published Grade13 totals never recover them. John Muir remains outside conflicting CCD/native grade scope. Each school uses its own Census Day K–12 individual FRPM ratio and complete regular Smarter Balanced All Students grade3–8 valid-score aggregation. Conditional sampling intervals propagate every model member with fixed deleted regression scale; Combined uses maximum positive subject covariance and displays the smaller subject count only, never a paired denominator.'
COUNT_NOTE = 'Overall Total is reconciled to Total Students Tested with Scores and the four performance levels; met-plus-exceeded counts reconcile to each native two-decimal rate. Every expected grade requires at least11 valid performance scores, with no missing component recovery from Grade13. The282 released subject aggregates all have at least38 valid scores. Approximate conditional95% intervals use Jeffreys-smoothed binomial variance, all-member(I−H) propagation and fixed deleted scales. Combined uses maximum positive subject covariance and displays the smaller subject count only; enrollment and participation never substitute.'
INCOME_LABEL = 'Individual CALPADS FRPM eligibility'
INCOME_DEFINITION = 'Each school’s own K–12 individually eligible FRPM count divided by its own primary-or-short-term CALPADS Census Day enrollment on October2,2024, certified February14,2025. Eligibility includes meal applications, alternative household-income forms, homelessness, migrant or tribal-foster statuses, CalWORKs/food-stamp direct certification and foster matching. This differs from universally available meals, ages5–17 measures, free-only counts and LCFF funding. Income from another year, CCD enrollment and guessed identities never substitute.'
ADAPTER_CONTRACT_SHA = 'b200d01cc6cbf02583f1db5ca59bcc4d7db2ae60c67eb0acb96b530066fb7dcb'
NORMALIZED_PAYLOAD_SHA = 'b32226a3b5270ba68de30efb6c9a995e0f7ab1372bec8e4d0edd023c4cef2471'


def prose(value):
    replacements={'NCES0634320':'NCES 0634320','nativeCA-3768338':'native CA-3768338','CDS3768338':'CDS 3768338','All143':'All 143','supports141':'supports 141','141 Math,141 ELA and141':'141 Math, 141 ELA and 141','Grade13':'Grade 13','grade3–8':'grades 3–8','least11':'least 11','The282':'The 282','least38':'least 38','conditional95%':'conditional 95%','all-member(I−H)':'all-member (I−H)','October2,2024':'October 2, 2024','February14,2025':'February 14, 2025','ages5–17':'ages 5–17'}
    for old,new in replacements.items():value=value.replace(old,new)
    return value
MODEL_SCOPE=prose(MODEL_SCOPE);COUNT_NOTE=prose(COUNT_NOTE);INCOME_DEFINITION=prose(INCOME_DEFINITION)


def same(actual,expected):
    return roster_audit.fingerprint(actual)==roster_audit.fingerprint(expected)


def cohorts():
    return [dict(id='grade',level='ES',assessment=ASSESSMENT,label='Grade schools · regular Smarter Balanced',grades='Complete expected native grades 3–8; All Students regular Smarter Balanced valid performance scores',standard=STANDARD,source_url=roster_audit.SOURCES['assessment']['url'],source='assessment',allow_point_only=False,outcome='Standard Met or Exceeded',note='San Diego Unified · individual CALPADS K–12 FRPM · verified scored counts · approximate conditional sampling intervals')]


def semantic_sources():
    names=['semantic_sources','adapter_contract','_guard_current_bodies','require_frozen_inputs','load_inputs','build','validate','extract','prepare','same','cohorts','outcome','build_snapshot','_validate_current_evidence','validate_canonical','validate_exports','validate_existing_namespace']
    source=Path(__file__).read_text();nodes={n.name:n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)and n.name in names}
    if set(nodes)!=set(names):raise ValueError('Complete normalized semantic declarations required')
    declarations={n:ast.get_source_segment(source,nodes[n]) for n in names}
    for name,value in declarations.items():
        value=re.sub(r"original_payload='[a-f0-9]{64}'","original_payload='IMMUTABLE_NORMALIZED_LITERAL'",value)
        declarations[name]=re.sub(r"original_adapter='[a-f0-9]{64}'","original_adapter='IMMUTABLE_ADAPTER_LITERAL'",value)
    return declarations


def _guard_current_bodies():
    """Compare actual bodies directly before a mutable authorizer/helper can run."""
    modules=[(globals(),Path(__file__),None),
        (vars(roster_audit),ROOT/'scripts/audit_san_diego.py','568677688041da576a36c491ce3fb452c713aae968eba447fa598e1578fa186d'),
        (vars(model_audit),ROOT/'scripts/audit_san_diego_models.py','f0d70bbf82fff44d8f7487e8813769df002cb48bb4f151c74caf0dadccfe07fd')]
    for namespace,path,immutable_pin in modules:
        contents=path.read_bytes()
        if immutable_pin is not None and hashlib.sha256(contents).hexdigest()!=immutable_pin:
            raise ValueError('Complete trusted upstream scientific code changed: '+str(path))
        compiled=compile(contents.decode(),str(path),'exec',dont_inherit=True)
        reference={c.co_name:c for c in compiled.co_consts if isinstance(c,types.CodeType)and not c.co_name.startswith('<')}
        for name,body in reference.items():
            actual=namespace.get(name)
            if not isinstance(actual,types.FunctionType)or actual.__code__!=body:
                raise ValueError('Current trusted scientific or normalized authorizer body changed: '+name)


def adapter_contract():
    return dict(dataset=DATASET,expected_n=EXPECTED_N,assessment=ASSESSMENT,standard=STANDARD,model_scope=MODEL_SCOPE,count_note=COUNT_NOTE,income_label=INCOME_LABEL,income_definition=INCOME_DEFINITION,cohort_metadata=cohorts(),semantic_sources=semantic_sources())


def require_frozen_inputs(roster,numerical):
    """Current semantic contracts and all six complete audit/code/test pins precede every write."""
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    model_audit.require_runtime_contract()
    original_adapter='b200d01cc6cbf02583f1db5ca59bcc4d7db2ae60c67eb0acb96b530066fb7dcb'
    if ADAPTER_CONTRACT_SHA!=original_adapter or roster_audit.fingerprint(adapter_contract())!=original_adapter:
        raise ValueError('San Diego Unified current normalized population/assessment/income/count/interval typed contract changed')
    public_pins=dict(sha256=NUMERICAL_SHA,bytes=NUMERICAL_BYTES,policy=NUMERICAL_POLICY_SHA,code=NUMERICAL_CODE_SHA,tests=NUMERICAL_TESTS_SHA)
    immutable_pins=dict(sha256='132b913f6fefd68a48ed2fc8980d8c03beb5b1aef170d77a68a3de4a62482b32',bytes=2168552,
        policy='4e3d2efb762a868000a76fdd17972b9372483f21f33fd5d7003e66041f1f4039',
        code='f0d70bbf82fff44d8f7487e8813769df002cb48bb4f151c74caf0dadccfe07fd',
        tests='361cca41f1a849841917869fa0ec0034368af51fe65c64c5c941e2ac0a7a7fc4')
    if not same(public_pins,immutable_pins):raise ValueError('San Diego Unified complete immutable numerical pin/strict byte-size contract changed')
    model_audit.require_frozen_roster(roster)
    for path,expected,label in [('scripts/audit_san_diego_models.py',NUMERICAL_CODE_SHA,'code'),('tests/test_san_diego_models.py',NUMERICAL_TESTS_SHA,'tests')]:
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=expected:raise ValueError('San Diego Unified frozen numerical '+label+' changed')
    content=model_audit.OUTPUT.read_bytes()
    if len(content)!=NUMERICAL_BYTES or hashlib.sha256(content).hexdigest()!=NUMERICAL_SHA or not same(numerical,json.loads(content)):
        raise ValueError('San Diego Unified complete numerical evidence fingerprint changed')
    if (roster_audit.fingerprint(model_audit.POLICY)!=NUMERICAL_POLICY_SHA or not same(model_audit.POLICY,numerical['policy'])
        or not same(model_audit.SUBJECTS,[m['subject'] for m in numerical['models']])
        or not same(model_audit.MIN_SCHOOLS,numerical['policy']['minimum_usable_subject_schools'])
        or not same(model_audit.NUMERIC_POLICY_SHA,numerical['numeric_policy_sha256'])
        or not same(model_audit.RUNTIME_CONTRACT_SHA,numerical['runtime_contract_sha256'])
        or any(m['assessment']!=model_audit.ASSESSMENT or m['assessment_standard']!=model_audit.STANDARD for m in numerical['models'])):
        raise ValueError('San Diego Unified current numerical policy/definition/count/interval semantics differ from complete frozen evidence')
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    reference={c.co_name:c for c in compiled.co_consts if isinstance(c,types.CodeType)}
    for name in semantic_sources():
        actual=globals()[name]
        if not isinstance(actual,types.FunctionType)or actual.__code__!=reference[name]:raise ValueError('Current normalized scientific/provenance/comparison helper changed: '+name)
    model_audit.validate(numerical)


def load_inputs():
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    roster = model_audit.load_roster()
    numerical = json.loads(model_audit.OUTPUT.read_bytes())
    require_frozen_inputs(roster, numerical)
    if (numerical['hard_holds'] or numerical['status'] != 'numerically_verified_pending_integration'
            or numerical['approved_for_source'] is not False or roster['approved_for_source'] is not False
            or numerical['approved_for_modeling'] is not False or roster['approved_for_modeling'] is not False
            or len(numerical['models']) != 3
            or {(m['level'], m['subject']) for m in numerical['models']} != {('ES', s) for s in model_audit.SUBJECTS}
            or len(numerical['frozen_population']['grade_school_configuration_ids']) != 143
            or any(m['status'] != 'numerically_verified_pending_integration'
                   or m['coefficients']['n'] != EXPECTED_N[m['subject']]
                   or m['intervals']['available_for_entire_model'] is not True
                   or m['coverage']['ten_valid_scored_floor_certified'] is not True for m in numerical['models'])):
        raise ValueError('San Diego Unified numerical audit has unresolved grade-school release or population holds')
    return roster, numerical

def outcome(link,subject,refs):
    value=link['subjects']['ES'][subject];rate=value['proficiency'];scored=value['valid_scores'];available=rate is not None and scored is not None
    variance=model_audit.verified_sampling_variance(rate,scored)if available else None
    raw=copy.deepcopy(refs['outcomes'][subject])
    tested_raw={str(e['grade']):{k:e['raw'][k]for k in model_audit.COUNT_FIELDS}for e in value['exact_original_expected_grade_refs']}
    return dict(proficiency=rate,tested=scored,raw_tested=tested_raw,
        valid_score_evidence=dict(verified=True,year=2025,school_id=link['school_id'],subject=subject,population='Regular Smarter Balanced All Students complete expected grades 3–8',field='Overall Total reconciled valid performance scores',source_refs=raw)if available else None,
        exclusion=value['exclusion'],source='assessment',source_row=min(value['all_original_school_subject_source_rows'],default=0),
        raw=dict(applicable=value['applicable'],native_usable=value['source_usable'],outcome_basis='complete_expected_grade_proficient_counts_divided_by_valid_performance_scores',
            native_school_id=link['native_school_id'],source_refs=raw,complete_source_sha256=model_audit.ROSTER_SHA,
            expected_grades=value['expected_grades'],proficient_count=value['proficient_count'],valid_score_count=scored,sampling_variance=variance,interval_availability=available,ten_valid_scored_floor_certified=available,
            Grade13_reference=None if value['native_all_grades13']is None else dict(source_row=value['native_all_grades13']['source_row'],all_grades13_counts_match_complete_components=value['all_grades13_counts_match_expected_complete_components']),
            missing_components_never_recovered_from13=True,count_note=COUNT_NOTE))


def build_snapshot(roster,numerical):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    require_frozen_inputs(roster,numerical)
    configurations=set(numerical['frozen_population']['grade_school_configuration_ids'])
    selected,coverage=model_audit.selected_inputs(roster,'reading');refs_by_id={r['school_id']:r['source_refs']for r in selected};refs_by_id.update({r['school_id']:r['source_refs']for r in coverage['excluded_configuration_records']})
    if set(refs_by_id)!=configurations:raise ValueError('Complete143-profile normalized roster differs from exact source')
    raw=roster['raw_inputs'];directory={e['raw']['NCESSCH']:e['raw']for e in raw['directory']['records']};schools=[]
    for link in sorted(roster['roster_links'],key=lambda r:r['school_id']):
        key=link['school_id']
        if(key in configurations)is not link.get('prospective_lower_profile'):raise ValueError('Normalized lower profile scope differs from immutable source')
        if key not in configurations:continue
        c=directory[key];income=link['income'];refs=refs_by_id[key]
        schools.append(dict(id=key,ncessch=key,cohort='grade',name=link['name'],district_id=roster_audit.LEA,district=c['LEA_NAME'],city=c['LCITY']or None,county='San Diego',enrollment=income['enrollment'],low_income=income['eligible'],income=income['percentage'],
            income_source='frpm',income_row=income['source_row'],income_raw=dict(individual_income=copy.deepcopy(income),source_refs=copy.deepcopy(refs['income']),complete_source_sha256=model_audit.ROSTER_SHA,valid_score_denominator=False),
            identity_raw=dict(ncessch=key,native_school_id=link['native_school_id'],ccd_native_school_id=c['ST_SCHID'],source_refs=copy.deepcopy(refs),complete_source_sha256=model_audit.ROSTER_SHA,ccd_flags=copy.deepcopy(link['ccd_flags']),grade_evidence=copy.deepcopy(link['grade_evidence']),native_administrative_labels=copy.deepcopy(link['native_administrative_labels']),ccd_membership_reference=copy.deepcopy(refs['membership'])),
            outcomes={s:outcome(link,s,refs)for s in ['math','reading']}))
    if len(schools)!=143:raise ValueError('Release requires143 exact searchable profiles')
    for model in numerical['models']:
        by_id={s['id']:s for s in schools}
        for row in model['inputs']:
            school=by_id[row['school_id']];rates={s:school['outcomes'][s]['proficiency']for s in ['math','reading']};counts={s:school['outcomes'][s]['tested']for s in ['math','reading']};y=(rates['math']+rates['reading'])/2 if model['subject']=='combined'else rates[model['subject']]
            if not same((school['income'],y,counts,school['enrollment'],school['low_income']),(row['income_pct'],row['outcome_pct'],row['valid_scores_by_subject'],row['income_enrollment'],row['individual_FRPM_count'])):raise ValueError('Exact normalized income/weighted rates/verified counts differ from audited models')
    source_audit=dict(complete_source_reference=copy.deepcopy(numerical['retained_source_reference']),complete_numerical_reference=dict(path='data/source/san-diego-model-audit.json',sha256=NUMERICAL_SHA,bytes=NUMERICAL_BYTES),
        audit_code_test_references={k:copy.deepcopy(v)for k,v in numerical['sources'].items()if k in ['source_audit_code','source_audit_tests']},numerical_code_test_references=dict(code=dict(path='scripts/audit_san_diego_models.py',sha256=NUMERICAL_CODE_SHA),tests=dict(path='tests/test_san_diego_models.py',sha256=NUMERICAL_TESTS_SHA)),
        immutable_raw_input_fingerprint=model_audit.SOURCE_RAW_SHA,immutable_schema_fingerprint=model_audit.SOURCE_SCHEMA_SHA,immutable_definition_fingerprint=model_audit.SOURCE_DEFINITION_SHA,immutable_identity_fingerprint=model_audit.SOURCE_IDENTITY_SHA,immutable_source_policy_fingerprint=model_audit.SOURCE_POLICY_SHA,immutable_source_runtime_fingerprint=model_audit.SOURCE_RUNTIME_SHA,immutable_numerical_policy_fingerprint=NUMERICAL_POLICY_SHA,immutable_numerical_runtime_fingerprint=model_audit.RUNTIME_CONTRACT_SHA,normalized_metadata_fingerprint=ADAPTER_CONTRACT_SHA,
        operational_roster=copy.deepcopy(numerical['source_coverage']),retained_scope_exclusions=copy.deepcopy(numerical['retained_scope_exclusions']),retained_outside_source_profiles=copy.deepcopy(numerical['retained_outside_source_profiles']),enrollment_reconciliation=copy.deepcopy(roster['enrollment_reconciliation']),
        subject_coverage={m['subject']:copy.deepcopy(m['coverage'])for m in numerical['models']},native_assessment_definition=dict(state='CA',name=ASSESSMENT,year=2025,level='ES',grades=cohorts()[0]['grades'],standard=STANDARD,source_url=roster_audit.SOURCES['assessment']['url']),count_definition_status=copy.deepcopy(numerical['count_definition_status']),
        release_basis=dict(exact_source_roster_replayed=True,numerical_audit_without_holds=True,minimum_subject_schools=30,historical_audits_approved_for_source=False,historical_audits_approved_for_modeling=False,all_models_point_only=False,normalized_source_approved=True,district_modeling_approved=True,verified_valid_score_denominators_available=True,ten_valid_scored_floor_certified=True,all_model_members_have_conditional_intervals=True,note='Only this separately validated exact2024–25 lower regular Smarter Balanced contract is ready. Historicalsource/numerical artifacts retainfalse approvals; high/mixed/conflicting/outside scopes remain separate.'))
    selection=dict(policy=copy.deepcopy(model_audit.POLICY),frozen_source_population=copy.deepcopy(numerical['frozen_population']),directory_school_ids=[s['id']for s in schools],subject_models={m['model_id']:dict(level=m['level'],subject=m['subject'],school_ids=[r['school_id']for r in m['inputs']],population_sha256=m['population_sha256'])for m in numerical['models']});selection['sha256']=roster_audit.fingerprint(selection)
    sources=copy.deepcopy(roster['sources'])
    for key,path,digest in [('roster_audit','data/source/san-diego-district-audit.json',model_audit.ROSTER_SHA),('numerical_audit','data/source/san-diego-model-audit.json',NUMERICAL_SHA),('source_audit_code','scripts/audit_san_diego.py',model_audit.SOURCE_CODE_SHA),('source_audit_tests','tests/test_san_diego_audit.py',model_audit.SOURCE_TESTS_SHA),('numerical_audit_code','scripts/audit_san_diego_models.py',NUMERICAL_CODE_SHA),('numerical_audit_tests','tests/test_san_diego_models.py',NUMERICAL_TESTS_SHA)]:sources[key]=dict(path=path,url=PROJECT_SOURCE+path,sha256=digest)
    coverage_note='San Diego Unified independent district comparison: all143 lower profiles remain searchable;141 schools enter each fixed Math,ELA and Combined model. Complete regular Smarter Balanced expected-grade valid-score counts aggregate each school rate. Porter and Nipaquay retain missing components; Grade13 totals never recover them. John Muir’s grade conflict stays outside. Own CALPADS Census Day K–12 individual FRPM income, verified counts and approximate conditional sampling intervals remain distinct from administrative enrollment and universal meals. Programs, admissions, provider roles and geography remain unknown.'
    details=[MODEL_SCOPE,'Separate unweighted fixed Math, ELA and Combined OLS models use141 schools per subject and423 explicit deleted-school fits. Combined independently fits the equal subject-rate mean with its own scale and external studentization. Filters never refit models. Associations do not establish causal school effectiveness or overall quality.',
        'Each expected regular Smarter Balanced native grade3–8 must supply its original valid performance-score count and met-plus-exceeded count. Aggregation sums these counts; it never averages grade percentages. All Students group1 and Smarter Balanced B remain distinct from CAA. Grade13 includes3–8 and11 and cannot recover absent or masked expected components.',INCOME_DEFINITION,COUNT_NOTE,
        'The141 eligible schools have rank-two full and deleted income designs and positive finite scales. Edison Elementary has the highest Cook distance in allthree models and stays included; income extremes and influence never remove a school. Predictions are unbounded, with no enrollment weights, shrinkage or clamping.',
        'All143 same-year grade profiles retain exact NCES/CDS identity. Porter and Nipaquay retain original missing expected components and unavailable subject rates. Fletcher’s CCD enrollment stays missing while its own native K–12 enrollment163 supports individual FRPM income. John Muir’s CCDK–8/nativeK–12 disagreement stays outside;41 reporting-prefix charters and one unsupported NPS profile do not join by names or prefix.',
        'CCD district enrollment95,175 differs from native exact-roster K–12 total94,991 by184. Known CCD school totals94,828 omit Fletcher’s unavailable count. The differences have unassigned causes; no school income, score denominator or enrollment is repaired.',
        'The full linked source retains3,789 needed original records and169,260 typed cells, complete primary definitions and exact18,189 omitted-row inventories. Compact references preserve original member/worksheet/row/field evidence in the district guide.',
        'Programs are Unclassified; admissions, provider roles, coordinates and boundaries remain unknown. K–12 economic eligibility differs from assessed grades and local household income. One year only; assessment thresholds and income definitions cannot form a national ranking.']
    # Space only newly authored explanatory text; immutable raw source labels stay exact.
    replacements={'all143':'all 143',';141':'; 141','Math,ELA':'Math, ELA','use141':'use 141','and423':'and 423','grade3–8':'grades 3–8','group1':'group 1','includes3–8 and11':'includes 3–8 and 11','The141':'The 141','allthree':'all three','All143':'All 143','enrollment163':'enrollment 163','CCDK–8/nativeK–12':'CCD K–8/native K–12',';41':'; 41','enrollment95':'enrollment 95','total94':'total 94','by184':'by 184','totals94':'totals 94','retains3':'retains 3','and169':'and 169','exact18':'exact 18','Grade13':'Grade 13'}
    def readable(v):
        for old,new in replacements.items():v=v.replace(old,new)
        return v
    coverage_note=readable(coverage_note);details=[readable(v)for v in details]
    return dict(schema_version=1,dataset=DATASET,year=2025,academic_year='2024–25',state=dict(id='CA',name='California'),name='San Diego Unified 2024–25 regular Smarter Balanced district comparison',region='san-diego',region_name='San Diego Unified',statewide=False,comparison='San Diego Unified · {year} · {assessment} · {note}',prepare_script='scripts/prepare_san_diego.py',source_url=roster_audit.SOURCES['assessment']['url'],retrieved='2026-10-14',model_scope=MODEL_SCOPE,release_status='ready',approved_for_source=True,approved_for_modeling=True,map_source='School coordinates and district boundaries are unavailable in the audited San Diego Unified source release.',
        income_definition=dict(label=INCOME_LABEL,definition=INCOME_DEFINITION,url=roster_audit.SOURCES['frpm']['url']),sources=sources,cohorts=cohorts(),schools=schools,selection=selection,source_audit=source_audit,coverage_note=coverage_note,methodology=dict(summary='San Diego Unified independent regular Smarter Balanced grade-school models with individual CALPADS K–12 FRPM, verified score counts and approximate conditional sampling intervals.',details=details,sources=[dict(label=label,url=sources[key]['url'])for key,label in [('assessment','CDE 2025 regular Smarter Balanced original research results'),('research_layout','CDE 2025 subject/grade/performance-score definitions'),('frpm','CDE 2024–25 individual CALPADS FRPM eligibility and enrollment'),('directory','CCD exact same-year school identities'),('membership','CCD supplemental membership'),('ccd_state_notes','CCD original reporting notes')]]))


def build():
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    return build_snapshot(*load_inputs())

def validate(payload, expected=None):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    return _validate_current_evidence(payload,expected)

def _validate_current_evidence(payload, expected=None, numerical=None):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    # Expected dictionaries never authorize themselves. The complete exact
    # normalized payload has its own immutable literal semantic fingerprint,
    # while all linked evidence and current definitions are freshly checked.
    roster=model_audit.load_roster()
    if numerical is None:numerical=json.loads(model_audit.OUTPUT.read_bytes())
    require_frozen_inputs(roster,numerical)
    original_payload='b32226a3b5270ba68de30efb6c9a995e0f7ab1372bec8e4d0edd023c4cef2471'
    if NORMALIZED_PAYLOAD_SHA!=original_payload or roster_audit.fingerprint(payload)!=original_payload:
        raise ValueError('San Diego Unified normalized payload differs from immutable original contract')
    if expected is not None and roster_audit.fingerprint(expected)!=original_payload:
        raise ValueError('San Diego Unified caller-provided expected payload changed; it cannot self-authorize')
    return payload['source_audit']

def extract(destination=EXTRACT):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    payload = build()
    Path(destination).write_text(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n')
    return payload

def validate_canonical(payload, database, numerical, extract_path=EXTRACT):
    """Read every scoped canonical input/result and compare with the passed audits."""
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    _validate_current_evidence(payload,numerical=numerical)
    cohort = payload['cohorts'][0]
    assessment_id = definition_id(DATASET, 2025, cohort['assessment'], 'ES')
    income_id = DATASET + ':income'
    profiles = {s['id']: s for s in payload['schools']}
    number = lambda value: None if value is None else float(value)
    namespace = DATASET + ':%'
    with closing(connect(database)) as db:
        datasets = [dict(r) for r in db.execute('SELECT * FROM dataset WHERE id=? OR id LIKE ?', (DATASET, namespace))]
        if not same(datasets, [dict(id=DATASET, state='CA', name=payload['name'],
                model_scope=payload['model_scope'], status='ready')]):
            raise ValueError('San Diego Unified canonical dataset release metadata changed')
        sources = dict(payload['sources'])
        sources['extract'] = dict(path=str(Path(extract_path).resolve().relative_to(ROOT)),
                                 url=payload['source_url'], sha256=hashlib.sha256(Path(extract_path).read_bytes()).hexdigest())
        expected_sources = {DATASET + ':' + key: dict(id=DATASET + ':' + key, dataset_id=DATASET,
            path=source['path'], url=source['url'], sha256=source['sha256'], imported_at=payload['retrieved'])
            for key, source in sources.items()}
        actual_sources = {r['id']: dict(r) for r in db.execute(
            'SELECT * FROM source WHERE dataset_id=? OR id LIKE ?', (DATASET, namespace))}
        if not same(actual_sources, expected_sources):
            raise ValueError('San Diego Unified canonical source provenance changed')
        definitions = [dict(r) for r in db.execute('SELECT * FROM assessment_definition WHERE id LIKE ?', (DATASET + ':%',))]
        expected_definition = dict(id=assessment_id, state='CA', name=cohort['assessment'], year=2025,
            level='ES', grades=cohort['grades'], standard=cohort['standard'], source_url=cohort['source_url'])
        income_rows = [dict(r) for r in db.execute('SELECT * FROM economic_definition WHERE id LIKE ?', (DATASET + ':%',))]
        expected_income = dict(id=income_id, name=payload['income_definition']['label'],
            definition=payload['income_definition']['definition'], source_url=payload['income_definition']['url'])
        if not same(definitions, [expected_definition]) or not same(income_rows, [expected_income]):
            raise ValueError('San Diego Unified canonical native assessment/income definition changed')
        # SQLite foreign keys verify each referenced identity but do not require
        # source/definition/model ownership to match the observation's dataset.
        # Include every namespace reference so a foreign owner cannot hide rows
        # from an otherwise correct dataset-only count. Native school IDs remain
        # shared with Pennsylvania's independent statewide release and other dataset-composite namespaces.
        school_rows = list(db.execute('SELECT * FROM school WHERE dataset_id=? OR source_id LIKE ?',
                                      (DATASET, namespace)))
        economic_rows = list(db.execute('''SELECT * FROM economic_observation WHERE
            dataset_id=? OR definition_id LIKE ? OR source_id LIKE ?''', (DATASET, namespace, namespace)))
        observation_rows = list(db.execute('''SELECT * FROM assessment_observation WHERE
            dataset_id=? OR definition_id LIKE ? OR source_id LIKE ?''', (DATASET, namespace, namespace)))
        if len(school_rows) != 143 or len(economic_rows) != 143 or len(observation_rows) != 286:
            raise ValueError('San Diego Unified canonical profile/observation row counts changed')
        schools = {r['school_id']: dict(r) for r in school_rows}
        economic = {r['school_id']: dict(r) for r in economic_rows}
        observations = {(r['school_id'], r['subject']): dict(r) for r in observation_rows}
        if set(schools) != set(profiles) or set(economic) != set(profiles) or set(observations) != {(key, subject) for key in profiles for subject in ['math', 'reading']}:
            raise ValueError('San Diego Unified canonical profile/observation membership changed')
        for order, profile in enumerate(payload['schools']):
            key = profile['id']
            school = dict(schools[key]); school['profile_json'] = json.loads(school['profile_json'])
            expected_school = dict(dataset_id=DATASET, school_id=key, name=profile['name'], district_id=profile['district_id'],
                district_name=profile['district'], city=profile['city'], county=profile['county'], profile_json=profile,
                source_id=DATASET + ':extract', source_order=order)
            econ = dict(economic[key]); econ['raw_json'] = json.loads(econ['raw_json'])
            expected_econ = dict(dataset_id=DATASET, school_id=key, year=2025, definition_id=income_id,
                name=profile['name'], enrollment=number(profile['enrollment']), low_income=number(profile['low_income']),
                percentage=profile['income'], source_label=payload['income_definition']['label'], raw_json=profile['income_raw'],
                source_id=DATASET + ':' + profile['income_source'], source_order=profile['income_row'])
            if not same(school, expected_school) or not same(econ, expected_econ):
                raise ValueError('San Diego Unified canonical raw profile/same-year individual income changed')
            for subject in ['math', 'reading']:
                value = profile['outcomes'][subject]
                actual = dict(observations[(key, subject)])
                actual['raw_value'], actual['raw_tested'] = json.loads(actual['raw_value']), json.loads(actual['raw_tested'])
                expected = dict(dataset_id=DATASET, school_id=key, definition_id=assessment_id, subject=subject,
                    proficiency=number(value['proficiency']), tested=value['tested'],
                    status='reported' if value['proficiency'] is not None else 'suppressed_or_not_reported',
                    raw_value=value['raw'], raw_tested=value['raw_tested'], source_id=DATASET + ':' + value['source'], source_order=value['source_row'])
                if not same(actual, expected):
                    raise ValueError('San Diego Unified canonical native outcome/raw exclusion/count evidence changed')
        model_rows = list(db.execute('''SELECT * FROM model_run WHERE
            dataset_id=? OR id LIKE ? OR definition_id LIKE ?''', (DATASET, namespace, namespace)))
        runs = {r['subject']: dict(r) for r in model_rows}
        if len(model_rows) != 3 or len(runs) != 3 or set(runs) != set(model_audit.SUBJECTS):
            raise ValueError('San Diego Unified canonical models require exactly three ES subject fits')
        digest = hashlib.sha256(json.dumps([(key, actual_sources[key]['sha256']) for key in sorted(actual_sources)]).encode()).hexdigest()
        total = 0
        for model in numerical['models']:
            subject = model['subject']; run = runs[subject]
            summary = json.loads(run.pop('summary_json'))
            expected_run = dict(id=f'{assessment_id}:{subject}:ols-v1:{digest[:12]}', dataset_id=DATASET,
                definition_id=assessment_id, subject=subject, method_version='ols-studentized-v1', input_sha256=digest)
            expected_summary = dict(year=2025, level='ES', assessment=ASSESSMENT, subject=subject,
                assessed_schools=143, excluded_schools=143 - model['coefficients']['n'], **model['coefficients'])
            exact = ['year', 'level', 'assessment', 'subject', 'assessed_schools', 'excluded_schools', 'n']
            if (not same(run, expected_run) or not same({k: summary.get(k) for k in exact}, {k: expected_summary[k] for k in exact})
                    or not model_audit.numeric_equal(summary, expected_summary)):
                raise ValueError('San Diego Unified canonical model metadata/coefficients differ from audited fits')
            saved = {r['school_id']: dict(r) for r in db.execute('SELECT * FROM model_result WHERE model_id=?', (run['id'],))}
            reference = {r['school_id']: r for r in model['results']}
            if set(saved) != set(reference):
                raise ValueError('San Diego Unified canonical result membership changed')
            for key, result in reference.items():
                actual = saved[key]
                exact_result = dict(model_id=run['id'], dataset_id=DATASET, school_id=key, actual=float(result['actual']))
                expected_result = exact_result | dict(predicted=result['predicted'], studentized=result['studentized'],low=result['low'],high=result['high'])
                if (not same({k: actual.get(k) for k in exact_result}, exact_result)
                        or not model_audit.numeric_equal(actual, expected_result)):
                    raise ValueError('San Diego Unified canonical counted/conditional result differs from audited district fit')
            total += len(saved)
        if total != 423 or db.execute('SELECT count(*) FROM model_result WHERE dataset_id=? OR model_id LIKE ?',
                                      (DATASET, namespace)).fetchone()[0] != total:
            raise ValueError('San Diego Unified canonical result count changed')
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('San Diego Unified canonical foreign-key integrity failed')
    return {'schools': len(profiles), 'observations': len(observations), 'models': len(runs), 'results': total}

def validate_exports(payload, output, numerical):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    _validate_current_evidence(payload,numerical=numerical)
    output = Path(output)
    schools = json.loads((output / 'schools.json').read_text())
    history = json.loads((output / 'history.json').read_text())
    coverage = json.loads((output / 'coverage.json').read_text())
    descriptor = json.loads((output / 'catalog.json').read_text())
    exported = {s['id']: s for s in schools['schools']}
    records = {r['school_id']: r for r in history['records']}
    profiles = {s['id']: s for s in payload['schools']}
    if (len(schools['schools']) != 143 or len(history['records']) != 143
            or set(exported) != set(profiles) or set(records) != set(profiles)):
        raise ValueError('San Diego Unified exported native source directory/history identities differ from selection')
    if set(schools['models']) != {'ES'} or set(schools['models']['ES']) != set(model_audit.SUBJECTS):
        raise ValueError('San Diego Unified export requires only the three independently audited ES models')
    expected_keys = {(2025, 'ES', ASSESSMENT, m['subject']) for m in numerical['models']}
    for summaries in [schools['history_models'], history['models']]:
        keyed = {(m['year'], m['level'], m['assessment'], m['subject']): m for m in summaries}
        if len(summaries) != 3 or len(keyed) != 3 or set(keyed) != expected_keys:
            raise ValueError('San Diego Unified history must retain exactly three audited ES model populations')
        if any(not same(summary, schools['models']['ES'][key[3]]) for key, summary in keyed.items()):
            raise ValueError('San Diego Unified historical model summaries differ from current district fits')
    for model in numerical['models']:
        subject = model['subject']
        actual_model = schools['models']['ES'][subject]
        expected_model = dict(year=2025, level='ES', assessment=ASSESSMENT, subject=subject,
                              assessed_schools=143, excluded_schools=143 - model['coefficients']['n'], **model['coefficients'])
        exact_model = ['year', 'level', 'assessment', 'subject', 'assessed_schools', 'excluded_schools', 'n']
        if (not same({k: actual_model.get(k) for k in exact_model}, {k: expected_model[k] for k in exact_model})
                or not model_audit.numeric_equal(actual_model, expected_model)):
            raise ValueError('San Diego Unified exported district coefficients/coverage differ from numerical audit')
        reference = {r['school_id']: r for r in model['results']}
        eligible = {s['id'] for s in schools['schools'] if subject in s['metrics']}
        if eligible != set(reference):
            raise ValueError('San Diego Unified exported subject membership differs from passed district audit')
        for key, result in reference.items():
            fields = ['actual', 'predicted', 'residual', 'studentized', 'low', 'high', 'leverage']
            metric = exported[key]['metrics'][subject]
            expected_metric = {k: result[k] for k in fields} | dict(tested=result['valid_scores'], cohort_n=model['coefficients']['n'])
            exact = ['actual', 'tested', 'cohort_n']
            if (not same({k: metric.get(k) for k in exact}, {k: expected_metric[k] for k in exact})
                    or not model_audit.numeric_equal(metric, expected_metric)
                    or not same(metric, records[key]['subjects'][subject])):
                raise ValueError('San Diego Unified per-school counted/conditional metric differs from verified district fit')
    for key, school in exported.items():
        profile = profiles[key]
        record = records[key]
        expected_subjects = {m['subject'] for m in numerical['models'] if key in {r['school_id'] for r in m['results']}}
        if set(school['metrics']) != expected_subjects or set(record['subjects']) != expected_subjects:
            raise ValueError('San Diego Unified profile/history subject set differs from exact audited eligibility')
        expected_exclusions = {s: profile['outcomes'][s]['exclusion'] for s in ['math', 'reading']
                               if profile['outcomes'][s]['exclusion'] is not None}
        if expected_exclusions:
            expected_exclusions['combined'] = '; '.join(
                ('Math' if s == 'math' else 'ELA') + ': ' + expected_exclusions[s]
                for s in ['math', 'reading'] if s in expected_exclusions)
        profile_fields = dict(level='ES', name=profile['name'], short=profile['name'],
            district=profile['district'], income=profile['income'], enrollment=None if profile['enrollment'] is None else float(profile['enrollment']),
            city=profile['city'], county=profile['county'], latitude=None, longitude=None,
            program='Unclassified', programs=['Unclassified'], exclusions=expected_exclusions)
        record_fields = dict(level='ES', year=2025, income_year=2025,
            assessment=ASSESSMENT, name=profile['name'], income=profile['income'],
            enrollment=None if profile['enrollment'] is None else float(profile['enrollment']), income_label=payload['income_definition']['label'],
            exclusions=expected_exclusions)
        if (set(school) != set(profile_fields) | {'id', 'metrics', 'history'}
                or set(record) != set(record_fields) | {'school_id', 'subjects'}
                or not same({k: school.get(k) for k in profile_fields}, profile_fields)
                or not same({k: record.get(k) for k in record_fields}, record_fields)
                or not same(school['history'], [record])):
            raise ValueError('San Diego Unified profile/history/exclusion/geography evidence changed')
    expected_coverage = {'grade': {'directory': 143, 'eligible': {m['subject']: m['coefficients']['n'] for m in numerical['models']}}}
    if not same(coverage, dict(year=2025, schools=143, cohorts=expected_coverage,
            source_audit=payload['source_audit'], exclusions=dict(Counter(
                reason for r in records.values() for reason in r['exclusions'].values())))):
        raise ValueError('San Diego Unified exported coverage/source exclusions differ from approved selection')
    cohort = payload['cohorts'][0]
    expected_levels = {'ES': dict(year=2025, label=cohort['label'], assessment=cohort['assessment'],
                                  outcome=cohort['outcome'], math_label='Math', note=cohort['note'])}
    header = dict(year=payload['academic_year'], assessment_year=2025,
        income_label=payload['income_definition']['label'], program_options=['Unclassified'],
        levels=expected_levels, history_years=[2025], coverage_note=payload['coverage_note'],
        methodology=payload['methodology'])
    if (set(schools) != set(header) | {'schools', 'models', 'history_models'}
            or set(history) != {'records', 'models'}
            or not same({k: schools.get(k) for k in header}, header)):
        raise ValueError('San Diego Unified exported native assessment definition or methodology changed')
    expected_descriptor = dict(schema_version=1, state=payload['state'], prepare_script=payload['prepare_script'],
        regions=[dict(id='san-diego', geography='san-diego', name=payload['region_name'], dataset=DATASET,
            statewide=False, status='ready', levels=['ES'], boundaries=None, comparison=payload['comparison'],
            audit=str((output / 'coverage.json').relative_to(ROOT)),
            schools=str((output / 'schools.json').relative_to(ROOT)),
            model_scope=payload['model_scope'], map_source=payload['map_source'])])
    if not same(descriptor, expected_descriptor):
        raise ValueError('San Diego Unified ready descriptor must retain distinct district and counted regular PSSA scope')
    return {m['model_id']: m['coefficients']['n'] for m in numerical['models']}

def validate_existing_namespace(payload, database, numerical, extract_path):
    """A repeat import must not erase evidence of a corrupt or foreign namespace."""
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    _validate_current_evidence(payload,numerical=numerical)
    namespace = DATASET + ':%'
    scopes = [
        ('dataset', 'id=? OR id LIKE ?', (DATASET, namespace)),
        ('source', 'dataset_id=? OR id LIKE ?', (DATASET, namespace)),
        ('assessment_definition', 'id LIKE ?', (namespace,)),
        ('economic_definition', 'id LIKE ?', (namespace,)),
        ('school', 'dataset_id=? OR source_id LIKE ?', (DATASET, namespace)),
        ('economic_observation', 'dataset_id=? OR definition_id LIKE ? OR source_id LIKE ?', (DATASET, namespace, namespace)),
        ('assessment_observation', 'dataset_id=? OR definition_id LIKE ? OR source_id LIKE ?', (DATASET, namespace, namespace)),
        ('model_run', 'dataset_id=? OR id LIKE ? OR definition_id LIKE ?', (DATASET, namespace, namespace)),
        ('model_result', 'dataset_id=? OR model_id LIKE ?', (DATASET, namespace)),
    ]
    with closing(connect(database)) as db:
        populated = any(db.execute('SELECT 1 FROM ' + table + ' WHERE ' + where + ' LIMIT 1', parameters).fetchone()
                        for table, where, parameters in scopes)
    if populated:
        validate_canonical(payload, database, numerical, extract_path)

def prepare(database=DEFAULT_DB, output=OUTPUT, extract_path=EXTRACT):
    compiled=compile(Path(__file__).read_text(),str(__file__),'exec',dont_inherit=True)
    trusted_guard=next(c for c in compiled.co_consts if isinstance(c,types.CodeType)and c.co_name=='_guard_current_bodies')
    if not isinstance(_guard_current_bodies,types.FunctionType)or _guard_current_bodies.__code__!=trusted_guard:
        raise ValueError('Current normalized body-guard authorizer changed')
    _guard_current_bodies()
    output, extract_path = Path(output).resolve(), Path(extract_path).resolve()
    # The shared helper emits repository-relative provenance/catalog links.
    # Reject unsupported destinations before opening any database transaction.
    output.relative_to(ROOT)
    extract_path.relative_to(ROOT)
    roster, numerical = load_inputs()
    payload = json.loads(Path(extract_path).read_text())
    _validate_current_evidence(payload,numerical=numerical)
    validate_existing_namespace(payload, database, numerical, extract_path)
    coverage = prepare_snapshot(payload, extract_path, output, database)
    descriptor_path = Path(output) / 'catalog.json'
    descriptor = json.loads(descriptor_path.read_text())
    descriptor['regions'][0].update(name=payload['region_name'], statewide=False,
        comparison=payload['comparison'], audit=str((Path(output) / 'coverage.json').relative_to(ROOT)))
    descriptor_path.write_text(json.dumps(descriptor, indent=2) + '\n')
    validate_exports(payload, output, numerical)
    validate_canonical(payload, database, numerical, extract_path)
    return coverage

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract', action='store_true')
    parser.add_argument('--extract-only', action='store_true', help='Rebuild normalized evidence without database import or exports')
    parser.add_argument('--database', type=Path, default=DEFAULT_DB)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--extract-path', type=Path, default=EXTRACT)
    args = parser.parse_args()
    if args.extract or args.extract_only:
        extract(args.extract_path)
    if args.extract_only:
        print(json.dumps({'dataset': DATASET, 'normalized_extract': str(args.extract_path)}, sort_keys=True))
    else:
        result = prepare(args.database, args.output, args.extract_path)
        print(json.dumps({k: result[k] for k in ['year', 'schools', 'cohorts']}, sort_keys=True))
