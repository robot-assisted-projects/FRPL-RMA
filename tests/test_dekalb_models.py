"""Original DeKalb source integrity, separate external studentization and point-only contracts."""
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import audit_dekalb_models as audit


class DeKalbModelAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster=audit.load_roster();cls.document=json.loads(audit.OUTPUT.read_text());cls.expected=audit.build(cls.roster)
        cls.models={m['subject']:m for m in cls.document['models']}
        audit.validate(cls.document,cls.expected)

    def test_compact_source_link_false_approvals_and_all_fixed_populations(self):
        d=self.document;self.assertEqual(d['hard_holds'],[]);self.assertFalse(d['approved_for_source']);self.assertFalse(d['approved_for_modeling'])
        self.assertEqual(len(d['source_profiles']),103);self.assertEqual(len(d['retained_scope_exclusions']),28)
        self.assertEqual(d['retained_outside_source_profiles'],[])
        self.assertEqual(d['source_coverage']['district_minus_reported_operational_enrollment'],0)
        ref=d['retained_source_reference'];self.assertEqual((ref['retained_original_record_count'],ref['retained_original_cell_count']),(2717,82124))
        self.assertEqual((ref['complete_original_record_count'],ref['complete_original_cell_count']),(28402,906008));self.assertEqual(ref['omitted_original_records'],25685);self.assertEqual(ref['sha256'],audit.ROSTER_SHA)
        self.assertNotIn('raw_inputs',d);self.assertNotIn('source_definition_evidence',d)
        self.assertEqual(len(d['frozen_population']['complete_directory_ncessch']),131);self.assertEqual(len(d['frozen_population']['complete_native_school_ids']),105)
        for sub in audit.SUBJECTS:
            m=self.models[sub];self.assertEqual(m['coefficients']['n'],103);self.assertEqual(m['coverage']['grade_school_configuration_profiles'],103)
            self.assertEqual(m['coverage']['excluded_configuration_profiles'],0);self.assertEqual(m['independent_verification']['explicit_deleted_fits'],103)
            self.assertEqual((m['diagnostics']['full_residual_degrees_of_freedom'],m['diagnostics']['deleted_residual_degrees_of_freedom']),(101,100))
            self.assertEqual(m['diagnostics']['income_design_rank'],2);self.assertGreater(m['diagnostics']['minimum_deleted_residual_scale'],0)

    def test_exact_original_row_member_header_fields_income_and_fraction_rate_pointers(self):
        raw=self.roster['raw_inputs'];tables={t:{e['source_row']:e['raw']for e in raw[t]['records']}for t in audit.roster_audit.TABLES}
        for m in self.document['models']:
            for r in m['inputs']:
                refs=r['source_refs'];link=self.roster['roster_links'][refs['roster_link_index']];self.assertEqual(link['school_id'],r['school_id']);self.assertIsNone(link['source_attribution_hold'])
                for ref in [refs['directory'],refs['membership'],refs['direct_certification']]+list(refs['outcomes'].values()):
                    if ref is None:continue
                    section=raw[ref['table']];self.assertEqual((ref['source_id'],ref['member']),(section['source_id'],section['member']));self.assertEqual(ref['fields'],[section['header'][i]for i in ref['columns']]);self.assertIs(type(ref['source_row']),int)
                directory=tables['directory'][refs['directory']['source_row']];self.assertEqual((directory['LEAID'],directory['ST_LEAID'],directory['NCESSCH'],directory['ST_SCHID']),('1301740','GA-644',r['school_id'],r['native_school_id']))
                n=tables['membership'][refs['membership']['source_row']];dc=tables['lunch'][refs['direct_certification']['source_row']]
                self.assertEqual((dc['DATA_GROUP'],dc['LUNCH_PROGRAM'],dc['TOTAL_INDICATOR'],dc['DMS_FLAG']),('Direct Certification','Not Applicable','Education Unit Total','Reported'));self.assertEqual(n['DMS_FLAG'],'Reported')
                self.assertEqual((r['income_enrollment'],r['reported_direct_certified_count']),(int(n['STUDENT_COUNT']),int(dc['STUDENT_COUNT'])));self.assertEqual(r['income_pct'],100*int(dc['STUDENT_COUNT'])/int(n['STUDENT_COUNT']))
                grades=refs['enrolled_grades'];self.assertEqual(grades['fields'],[raw['membership']['header'][i]for i in grades['columns']]);self.assertEqual(grades['member'],raw['membership']['member'])
                for grade,row in grades['source_rows'].items():
                    e=tables['membership'][row];self.assertEqual((e['NCESSCH'],e['GRADE']),(r['school_id'],grade))
                    if grade not in audit.roster_audit.LOWER_GRADES:self.assertEqual(e['STUDENT_COUNT'],'0')
                for sub in ['math','reading']:
                    ref=refs['outcomes'][sub]
                    if ref is None:self.assertIsNone(r['outcome_by_subject'][sub]);continue
                    e=tables['assessment'][ref['source_row']];self.assertTrue(all(e[k]==v for k,v in audit.ASSESSMENT_SELECTOR.items()));self.assertEqual(e['NCESSchoolID'],r['school_id'])
                    self.assertEqual(e['Subject'],audit.SUBJECT_VALUES[sub]);self.assertEqual(r['raw_published_rates'][sub],e[audit.RATE_FIELD]);self.assertEqual(r['outcome_by_subject'][sub],audit.original_rate(e[audit.RATE_FIELD]))

    def test_primary_high_mixed_charter_and_uncertified_eog_eoc_scope_are_preserved(self):
        p=self.document['frozen_population']
        self.assertEqual(set(p['primary_only_ids']),{'130174000635'})
        self.assertEqual((len(p['high_school_configuration_ids']),len(p['mixed_configuration_ids'])),(21,4))
        self.assertEqual(p['outside_charter_ids'],['130174004159']);self.assertEqual(p['unmatched_native_school_ids'],[])
        self.assertTrue(all(r['source_attribution_hold']is None for r in self.document['source_profiles']))
        self.assertFalse(self.document['source_coverage']['EOG_accelerated_EOC_population_certified'])
        self.assertIn('Medicaid',audit.POLICY['income_metadata']);self.assertIn('foster',audit.POLICY['income_metadata'])
        self.assertIn('does not certify attribution completeness',audit.POLICY['attribution']);self.assertIn('EOC',audit.STANDARD)
        for m in self.models.values():self.assertFalse(set(p['primary_only_ids']+p['outside_charter_ids'])&{r['school_id']for r in m['inputs']})

    def test_combined_uses_own_paired_fit_deletion_scale_and_t(self):
        m,e,c=[self.models[s]for s in audit.SUBJECTS]
        self.assertEqual([r['school_id']for r in m['inputs']],[r['school_id']for r in c['inputs']]);self.assertEqual(len(e['inputs']),103)
        # With identical x/cohorts OLS coefficients are linear, but scales and t are not.
        self.assertAlmostEqual(c['coefficients']['intercept'],(m['coefficients']['intercept']+e['coefficients']['intercept'])/2,places=11)
        self.assertAlmostEqual(c['coefficients']['slope'],(m['coefficients']['slope']+e['coefficients']['slope'])/2,places=11)
        for r in c['inputs']:self.assertEqual(r['outcome_pct'],(r['outcome_by_subject']['math']+r['outcome_by_subject']['reading'])/2)
        by_m={r['school_id']:r for r in m['results']};by_e={r['school_id']:r for r in e['results']}
        self.assertTrue(any(abs(r['studentized']-(by_m[r['school_id']]['studentized']+by_e[r['school_id']]['studentized'])/2)>.01 for r in c['results']))
        changed=copy.deepcopy(self.document)
        for r in changed['models'][2]['results']:r['studentized']=(by_m[r['school_id']]['studentized']+by_e[r['school_id']]['studentized'])/2
        with self.assertRaises(ValueError):audit.validate(changed,self.expected)

    def test_unweighted_full_and_all_309_deleted_fits_match_raw_design_studentization(self):
        total=0
        for m in self.document['models']:
            x=np.array([r['income_pct']for r in m['inputs']]);y=np.array([r['outcome_pct']for r in m['inputs']]);n=len(x);X=np.column_stack([np.ones(n),x]);b=np.linalg.lstsq(X,y,rcond=None)[0];p=X@b;res=y-p;sse=float(res@res);s2=sse/(n-2);H=X@np.linalg.inv(X.T@X)@X.T
            self.assertAlmostEqual(float(b[0]),m['coefficients']['intercept'],delta=2e-9);self.assertAlmostEqual(float(b[1]),m['coefficients']['slope'],delta=2e-9)
            for i,r in enumerate(m['results']):
                keep=np.arange(n)!=i;D=X[keep];db=np.linalg.lstsq(D,y[keep],rcond=None)[0];dr=y[keep]-D@db;dsse=float(dr@dr);scale=math.sqrt(dsse/(n-3));held=float(X[i]@db);h=float(X[i]@np.linalg.inv(D.T@D)@X[i]);t=(y[i]-held)/(scale*math.sqrt(1+h));cook=res[i]**2*H[i,i]/(2*s2*(1-H[i,i])**2);end=np.column_stack([np.ones(2),[x.min(),x.max()]]);shift=float(np.max(np.abs(end@b-end@db)))
                for actual,expected in [(r['predicted'],p[i]),(r['residual'],res[i]),(r['leverage'],H[i,i]),(r['studentized'],t),(r['cooks_distance'],cook),(r['deleted_intercept'],db[0]),(r['deleted_slope'],db[1]),(r['deleted_sse'],dsse),(r['deleted_residual_scale'],scale),(r['deleted_held_out_prediction'],held),(r['deleted_held_out_prediction_leverage'],h),(r['maximum_prediction_change_on_observed_income_range'],shift)]:self.assertAlmostEqual(actual,float(expected),delta=2e-9)
                total+=1
        self.assertEqual(total,309)

    def test_extremes_and_influence_remain_members_and_predictions_are_unclamped(self):
        for sub,key in [(s,'130174001999')for s in audit.SUBJECTS]:
            m=self.models[sub];self.assertEqual(sum(r['charter']=='Yes'for r in m['inputs']),7);self.assertEqual(m['diagnostics']['top_ten_cooks_distance'][0]['school_id'],key);self.assertIn(key,{r['school_id']for r in m['results']})
            self.assertEqual(m['diagnostics']['predictions_outside_percentage_range'],0);self.assertAlmostEqual(m['diagnostics']['income']['minimum'],0.5434782608695652,places=12);self.assertAlmostEqual(m['diagnostics']['income']['maximum'],63.53887399463807,places=12)
        x=np.linspace(0,100,40);y=np.clip(110-.8*x+np.sin(x)*2,0,100);b,rows=audit.fit_model(x,y,np.zeros(40));self.assertGreater(rows[0]['predicted'],100)
        for row in rows:row.update(low=None,high=None)
        deleted,_=audit.verify_independently(x,y,b,rows);self.assertEqual(len(deleted),40);self.assertGreater(rows[0]['predicted'],100)

    def test_original_rate_count_types_masks_zero_and_no_unverified_count_screen(self):
        for v,want in [('0',0.),('1',100.),('.52',52.),('*',None),('.1-.2',None),('',None),('1.01',None)]:self.assertEqual(audit.original_rate(v),want)
        for value in [False,0,1.,None]:
            with self.assertRaises(ValueError):audit.original_rate(value)
        for count,flag,want in [('0','Reported',0),('12','Reported',12),('12','Derived',None),('-9','Missing',None),('*','Suppressed',None)]:self.assertEqual(audit.original_count({'STUDENT_COUNT':count,'DMS_FLAG':flag}),want)
        for value in [False,12,12.]:
            with self.assertRaises(ValueError):audit.original_count({'STUDENT_COUNT':value,'DMS_FLAG':'Reported'})
        changed=copy.deepcopy(self.roster)
        for e in changed['raw_inputs']['assessment']['records']:
            for key in ['StudentGroup_TotalTested','StudentSubGroup_TotalTested','ProficientOrAbove_count','Lev1_count','Lev2_count','Lev3_count','Lev4_count']:e['raw'][key]='0'
        values,coverage=audit._selected_inputs_verified(changed,'math')
        self.assertEqual(values,self.models['math']['inputs']);self.assertEqual(coverage,self.models['math']['coverage'])

    def test_independent_selector_rejects_grade_income_identity_and_assessment_substitutions(self):
        key=self.models['math']['inputs'][0]['school_id']
        for mutation in ['high','span','membership','derived_income','rate','alternative','native_id','hold']:
            d=copy.deepcopy(self.roster);raw=d['raw_inputs'];link=next(r for r in d['roster_links']if r['school_id']==key)
            if mutation in ['high','span']:next(e for e in raw['directory']['records']if e['raw']['NCESSCH']==key)['raw'][{'high':'G_9_OFFERED','span':'GSHI'}[mutation]]={'high':'Yes','span':'12'}[mutation]
            elif mutation=='membership':next(e for e in raw['membership']['records']if e['raw']['NCESSCH']==key and e['raw']['TOTAL_INDICATOR']=='Education Unit Total')['raw']['STUDENT_COUNT']='0'
            elif mutation=='derived_income':next(e for e in raw['lunch']['records']if e['raw']['NCESSCH']==key and e['raw']['DATA_GROUP']=='Direct Certification')['raw']['DMS_FLAG']='Derived'
            elif mutation in ['rate','alternative','native_id']:
                e=next(e for e in raw['assessment']['records']if e['raw']['NCESSchoolID']==key and e['raw']['Subject']=='math'and e['raw']['GradeLevel']=='G38');e['raw'][{'rate':'ProficientOrAbove_percent','alternative':'AssmtType','native_id':'NCESSchoolID'}[mutation]]={'rate':'.999','alternative':'Alternate','native_id':'130174099999'}[mutation]
            else:link['source_attribution_hold']='Invented attribution hold'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):audit._selected_inputs_verified(d,'math')

    def test_direct_fit_rejects_exact_input_count_reference_and_scope_changes_before_fitting(self):
        m=self.models['math'];mutations=[lambda x:x.pop(),lambda x:x.reverse(),lambda x:x.append(copy.deepcopy(x[0])),lambda x:x[0].update(level='HS'),lambda x:x[0].update(income_year=2025.),lambda x:x[0].update(native_school_id='GA-644-9999'),lambda x:x[0].update(income_pct=False),lambda x:x[0].update(income_pct=x[0]['income_pct']+1e-12),lambda x:x[0].update(display_valid_scores=12),lambda x:x[0].update(sampling_variance=0.),lambda x:x[0].update(ten_valid_scored_floor_certified=True),lambda x:x[0]['source_refs']['membership'].update(source_row=1.),lambda x:x[0]['source_refs']['enrolled_grades']['source_rows'].update({'Grade 3':0}),lambda x:x[0]['raw_published_rates'].update(math='0')]
        for i,change in enumerate(mutations):
            values=copy.deepcopy(m['inputs']);change(values)
            with self.subTest(i=i),mock.patch.object(audit,'fit_model',side_effect=AssertionError('Never fit corrupt source input')),self.assertRaises(ValueError):audit.fit_audited_model(values,m['coverage'],'math')
        with mock.patch.object(audit,'fit_model',side_effect=AssertionError('No fit below minimum')),self.assertRaises(ValueError):audit.fit_audited_model(m['inputs'][:29],m['coverage'],'math')

    def test_current_numerical_policy_runtime_types_and_public_repins_fail_cached_replay(self):
        policy=copy.deepcopy(audit.POLICY);policy['models']='Drop influential schools and average full subject coefficients'
        mutations=[('POLICY',policy),('MIN_SCHOOLS',30.),('MIN_SCHOOLS',False),('SUBJECTS',['math','combined']),('SUBJECT_VALUES',{'math':'sci','reading':'ela'}),('ASSESSMENT','Different assessment'),('STANDARD','Different standard'),('ASSESSMENT_SELECTOR',dict(audit.ASSESSMENT_SELECTOR,GradeLevel='G03')),('INCOME_FIELDS',['LUNCH_PROGRAM','STUDENT_COUNT']),('RATE_FIELD','ProficientOrAbove_count'),('VERIFY_TOLERANCE',1.),('SOURCE_RAW_SHA','0'*64)]
        for field,value in mutations:
            with self.subTest(field=field),mock.patch.object(audit,field,value):
                repin=audit.roster_audit.fingerprint(audit.runtime_contract());pol=audit.roster_audit.fingerprint(audit.POLICY)
                with mock.patch.object(audit,'RUNTIME_CONTRACT_SHA',repin),mock.patch.object(audit,'NUMERIC_POLICY_SHA',pol):
                    with self.assertRaises(ValueError):audit.validate(self.document,self.expected)
                    with self.assertRaises(ValueError):audit.selected_inputs(self.roster,'math')

    def test_cached_replay_freshly_requires_complete_source_code_tests_secondary_and_current_source_literals(self):
        original=Path.read_bytes;secondary=audit.ROOT/'data/source/ccd-state-snapshots.json'
        for target in [audit.ROSTER,audit.SOURCE_CODE,audit.SOURCE_TESTS,secondary]:
            for missing in [True,False]:
                def read(path):
                    if path==target:
                        if missing:raise FileNotFoundError('Private missing immutable source fixture')
                        return b'{}'
                    return original(path)
                with self.subTest(path=target.name,missing=missing),mock.patch.object(Path,'read_bytes',read),self.assertRaises((ValueError,FileNotFoundError)):audit.validate(self.document,self.expected)
        for key in ['RAW_INPUT_SHA','ORIGINAL_SCHEMA_SHA','DEFINITION_INPUT_SHA','ORIGINAL_IDENTITY_SHA','STATE_EXTRACT_SHA','GA_SNAPSHOT_SHA']:
            with self.subTest(current_source=key),mock.patch.object(audit.roster_audit,key,'0'*64):
                repin=audit.roster_audit.fingerprint(audit.roster_audit.runtime_contract())
                with mock.patch.object(audit.roster_audit,'RUNTIME_CONTRACT_SHA',repin),mock.patch.object(audit.roster_audit,'LITERAL_RUNTIME_SHA',repin,create=True),self.assertRaises(ValueError):audit.validate(self.document,self.expected)
        opened=[];original_open=Path.open
        def capture(path,*args,**kwargs):
            if path==audit.ROSTER and (args[0]if args else kwargs.get('mode'))=='rb':opened.append(path)
            return original_open(path,*args,**kwargs)
        with mock.patch.object(Path,'open',capture):
            self.assertEqual(audit.validate(self.document,self.expected),{f'dekalb-2025-ES-{s}':103 for s in audit.SUBJECTS});self.assertEqual(len(opened),1)

    def test_all_counts_variances_endpoints_and_scored_floor_remain_modelwide_unavailable(self):
        for m in self.document['models']:
            self.assertFalse(m['approved_for_source']);self.assertFalse(m['approved_for_modeling']);self.assertFalse(m['valid_score_floor_certified']);self.assertFalse(m['intervals']['available_for_entire_model']);self.assertIsNone(m['intervals']['valid_score_counts']);self.assertIsNone(m['intervals']['sampling_variances'])
            for r in m['inputs']:
                self.assertEqual(r['valid_scores_by_subject'],{'math':None,'reading':None});self.assertIsNone(r['display_valid_scores']);self.assertIsNone(r['sampling_variance']);self.assertFalse(r['ten_valid_scored_floor_certified'])
            for r in m['results']:self.assertTrue(all(r[k]is None for k in ['valid_scores','sampling_variance','low','high']))
        real=audit.fit_model;seen=[]
        def capture(x,y,variance):seen.append(variance.copy());return real(x,y,variance)
        m=self.models['math']
        with mock.patch.object(audit,'fit_model',side_effect=capture):result=audit.fit_audited_model(m['inputs'],m['coverage'],'math')
        self.assertTrue(np.array_equal(seen[0],np.zeros(103)));self.assertTrue(all(r['low']is None and r['high']is None for r in result['results']))

    def test_rank_full_deleted_positive_scales_and_corrupt_fitter_are_hard_gates(self):
        m=self.models['math'];x=np.array([r['income_pct']for r in m['inputs']]);y=np.array([r['outcome_pct']for r in m['inputs']]);n=len(x)
        for a,b in [(np.full(n,20.),y),(x,10+.5*x),(np.r_[30.,np.full(n-1,20.)],y)]:
            with self.assertRaises(ValueError):audit.fit_model(a,b,np.zeros(n))
        y=10+.5*x;y[0]+=1;z=x-x.mean();X=np.column_stack([np.ones(n),z]);beta=np.linalg.lstsq(X,y,rcond=None)[0];p=X@beta;e=y-p;h=1/n+z*z/(z@z)
        b={'n':n,'intercept':float(beta[0]-beta[1]*x.mean()),'slope':float(beta[1]),'r2':float(1-(e@e)/((y-y.mean())@(y-y.mean())))};rows=[dict(actual=float(a),predicted=float(p),residual=float(e),leverage=float(h),studentized=0.,low=None,high=None)for a,p,e,h in zip(y,p,e,h)]
        with self.assertRaisesRegex(ValueError,'deleted-school residual scale'):audit.verify_independently(x,y,b,rows)
        real=audit.fit_model
        for location,key,bad in [('coefficients','intercept',0.),('coefficients','n',False),('results','predicted',float('inf')),('results','studentized',0.),('results','residual',False)]:
            def corrupt(x,y,v):
                b,r=real(x,y,v);(b if location=='coefficients'else r[0])[key]=bad;return b,r
            with self.subTest(key=key),mock.patch.object(audit,'fit_model',side_effect=corrupt),self.assertRaises(ValueError):audit.fit_audited_model(m['inputs'],m['coverage'],'math')

    def test_saved_metadata_counts_holds_exact_inputs_and_finite_metrics_reject_corruption(self):
        mutations=[lambda d:d.update(approved_for_source=0),lambda d:d.update(approved_for_modeling=True),lambda d:d['source_profiles'][0].update(source_attribution_hold='Invented'),lambda d:d['count_definition_status'].update(ten_valid_scored_floor_certified=True),lambda d:d['sources']['roster_audit'].update(sha256='0'*64),lambda d:d['models'][0]['inputs'][0].update(income_pct=25.),lambda d:d['models'][0]['coverage'].update(usable_schools=89),lambda d:d['models'][0]['intervals'].update(valid_score_counts=100),lambda d:d['models'][0]['results'][0].update(actual=d['models'][0]['results'][0]['actual']+1e-12),lambda d:d['models'][0]['results'][0].update(low=0.),lambda d:d['models'][0]['results'][0].update(sampling_variance=0.),lambda d:d['models'][0]['independent_verification'].update(tolerance_absolute=1.),lambda d:d['retained_scope_exclusions'].pop()]
        for change in mutations:
            d=copy.deepcopy(self.document);change(d)
            with self.assertRaises(ValueError):audit.validate(d,self.expected)
        for key in ['predicted','studentized','deleted_sse','deleted_residual_scale']:
            for bad in [False,float('nan')]:
                d=copy.deepcopy(self.document);d['models'][0]['results'][0][key]=bad
                with self.subTest(key=key,bad=bad),self.assertRaises(ValueError):audit.validate(d,self.expected)
        self.assertFalse(audit.numeric_equal(True,1.));self.assertFalse(audit.numeric_equal(2025.,2025));self.assertTrue(audit.numeric_equal(1.+1e-12,1.))

    def test_two_numerical_builds_and_read_only_offline_replay_are_identical(self):
        for path,sha in [(audit.ROSTER,audit.ROSTER_SHA),(audit.SOURCE_CODE,audit.SOURCE_CODE_SHA),(audit.SOURCE_TESTS,audit.SOURCE_TESTS_SHA)]:self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),sha)
        with tempfile.TemporaryDirectory()as t:
            a,b=Path(t)/'one.json',Path(t)/'two.json';one=audit.prepare(a);two=audit.prepare(b);self.assertEqual(one,two);self.assertEqual(a.read_bytes(),b.read_bytes());self.assertEqual(a.read_bytes(),audit.OUTPUT.read_bytes());before=a.read_bytes()
            with mock.patch.object(audit.roster_audit,'extract_raw_inputs',side_effect=AssertionError('No source re-extraction')),mock.patch.object(audit.roster_audit.subprocess,'Popen',side_effect=AssertionError('No original stream')):self.assertEqual(audit.prepare(a,check=True),one)
            self.assertEqual(before,a.read_bytes())

    def test_returned_builder_and_coherently_resigned_cache_expected_alias_cannot_authorize(self):
        changed=copy.deepcopy(self.expected);changed['models'][0]['results'][0]['studentized']+=.1
        with self.assertRaises(ValueError):audit.validate(changed,changed)
        with self.assertRaises(ValueError):audit.validate(self.document,changed)
        for cache,digest in [('_VERIFIED_EXPECTATION_CACHE','_VERIFIED_EXPECTATION_CACHE_SHA'),('EXPECTED_JSON','EXPECTED_SHA')]:
            with self.subTest(cache=cache),mock.patch.object(audit,cache,json.dumps(changed),create=True),mock.patch.object(audit,digest,audit.roster_audit.fingerprint(changed),create=True),self.assertRaises(ValueError):audit.validate(changed,changed)
        fresh=audit.build();self.assertEqual(fresh,self.document)
        opened=[];original_open=Path.open
        def capture(path,*args,**kwargs):
            if path==audit.ROSTER and (args[0]if args else kwargs.get('mode'))=='rb':opened.append(path)
            return original_open(path,*args,**kwargs)
        with mock.patch.object(Path,'open',capture):
            self.assertEqual(audit.validate(self.document,self.expected),{f'dekalb-2025-ES-{s}':103 for s in audit.SUBJECTS});self.assertEqual(len(opened),1)

    def test_cached_expected_freshly_requires_every_current_whole_original_primary_file(self):
        original_open=Path.open
        for evidence in audit.roster_audit.SOURCES.values():
            target=audit.ROOT/evidence['path']
            def changed_primary(path,*args,**kwargs):
                if path==target and args and args[0]=='rb':return io.BytesIO(b'X'*evidence['bytes'])
                return original_open(path,*args,**kwargs)
            with self.subTest(path=target.name),mock.patch.object(Path,'open',changed_primary),self.assertRaisesRegex(ValueError,'original source fingerprint'):
                audit.validate(self.document,self.expected)
        # A live original selector and original row metadata cannot authorize a
        # changed population by updating the public source runtime fingerprint.
        for key,value in [('ASSESSMENT_SELECTOR',dict(audit.roster_audit.ASSESSMENT_SELECTOR,GradeLevel='G03')),('ORIGINAL_INVENTORIES',dict(audit.roster_audit.ORIGINAL_INVENTORIES,assessment=0))]:
            with self.subTest(key=key),mock.patch.object(audit.roster_audit,key,value):
                resigned=audit.roster_audit.fingerprint(audit.roster_audit.runtime_contract())
                with mock.patch.object(audit.roster_audit,'RUNTIME_CONTRACT_SHA',resigned),self.assertRaises(ValueError):audit.validate(self.document,self.expected)

    def test_zero_income_and_published_rate_masks_remain_separate_from_eligibility(self):
        # Shadow rows exercise point-rate eligibility without changing any
        # original file, frozen source or exact production model membership.
        d=copy.deepcopy(self.roster);key=self.models['math']['inputs'][0]['school_id']
        link=next(r for r in d['roster_links']if r['school_id']==key)
        dc=next(e for e in d['raw_inputs']['lunch']['records']if e['raw']['NCESSCH']==key and e['raw']['DATA_GROUP']=='Direct Certification')
        dc['raw']['STUDENT_COUNT']='0';link['income']['percentage']=0.
        values,_=audit._selected_inputs_verified(d,'math')
        self.assertEqual(next(r for r in values if r['school_id']==key)['income_pct'],0.)
        for token in ['*','.1-.2','']:
            shadow=copy.deepcopy(self.roster);r=next(r for r in shadow['roster_links']if r['school_id']==key);r['subjects']['math']['usable']=False;r['subjects']['combined']['usable']=False
            e=next(e for e in shadow['raw_inputs']['assessment']['records']if e['raw']['NCESSchoolID']==key and e['raw']['Subject']=='math'and e['raw']['GradeLevel']=='G38');e['raw']['ProficientOrAbove_percent']=token
            shadow['cohorts']['grade_configuration']['subjects']['math']['member_ids'].remove(key)
            values,coverage=audit._selected_inputs_verified(shadow,'math')
            self.assertNotIn(key,{r['school_id']for r in values});self.assertEqual(coverage['grade_school_configuration_profiles'],103);self.assertEqual(coverage['excluded_configuration_profiles'],1)
            self.assertIn(key,{r['school_id']for r in audit.selected_inputs(self.roster,'math')[0]})


    def test_immutable_live_provenance_and_comparator_helpers_reject_coherent_direct_cached_forgeries(self):
        altered=copy.deepcopy(self.document);altered['models'][0]['results'][0]['predicted']+=1.
        for field,value in [('numeric_equal',lambda *a,**k:True),('_compare_numerical_documents',lambda *a,**k:{}),('table_reference',lambda *a,**k:None)]:
            with self.subTest(helper=field),mock.patch.object(audit,field,value):
                with self.assertRaises(ValueError):audit.validate(altered,altered)
                with self.assertRaises(ValueError):audit.validate(self.document,self.expected)
                with self.assertRaises(ValueError):audit.selected_inputs(self.roster,'math')
                with self.assertRaises(ValueError):audit.fit_audited_model(self.models['math']['inputs'],self.models['math']['coverage'],'math')
        real=audit.source_references
        def shifted(*args,**kwargs):
            refs=real(*args,**kwargs);refs['directory']['source_row']+=1;return refs
        with mock.patch.object(audit,'source_references',shifted):
            with self.assertRaises(ValueError):audit.build()
            with self.assertRaises(ValueError):audit.validate(self.document,self.expected)
            with self.assertRaises(ValueError):audit.selected_inputs(self.roster,'math')
            with self.assertRaises(ValueError):audit.fit_audited_model(self.models['math']['inputs'],self.models['math']['coverage'],'math')
        with mock.patch.object(audit,'build',lambda *a,**k:altered):
            with self.assertRaises(ValueError):audit.validate(altered,altered)
            with tempfile.TemporaryDirectory()as folder:
                target=Path(folder)/'forged.json'
                with self.assertRaises(ValueError):audit.prepare(target)
                self.assertFalse(target.exists())
        with mock.patch.object(audit,'require_frozen_roster',lambda *a,**k:None):
            with self.assertRaises(ValueError):audit.selected_inputs(self.roster,'math')
        self.assertEqual(audit.validate(self.document,self.expected),{f'dekalb-2025-ES-{s}':103 for s in audit.SUBJECTS})

    def test_current_source_selectors_full_deleted_fits_and_native_helpers_remain_runtime_bound(self):
        for helper in ['original_count','original_rate','load_roster','require_frozen_roster','frozen_population','selected_inputs','_selected_inputs_verified','verify_independently','fit_audited_model','_fit_original_inputs','build','validate','prepare']:
            with self.subTest(helper=helper),mock.patch.object(audit,helper,lambda *a,**k:None):
                with self.assertRaises(ValueError):audit.require_runtime_contract()
        # A public runtime self-repin cannot replace the fixed declaration hash.
        with mock.patch.object(audit,'numeric_equal',lambda *a,**k:True):
            repin=audit.roster_audit.fingerprint(audit.runtime_contract())
            with mock.patch.object(audit,'RUNTIME_CONTRACT_SHA',repin),self.assertRaises(ValueError):audit.require_runtime_contract()



if __name__=='__main__':unittest.main()
