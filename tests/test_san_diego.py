import copy
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import prepare_san_diego as sd
TABLES=['dataset','source','assessment_definition','economic_definition','school','economic_observation','assessment_observation','model_run','model_result']
WORK=ROOT/'data/build/san-diego-integration-implementation'


class SanDiegoNormalizedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster,cls.numerical=sd.load_inputs();cls.payload=json.loads(sd.EXTRACT.read_text());cls.profiles={s['id']:s for s in cls.payload['schools']};cls.links={r['school_id']:r for r in cls.roster['roster_links']}

    def test_normalized_exact143_profiles141_models_verified_counts_and_historical_false_flags(self):
        sd.validate(self.payload)
        self.assertEqual((self.payload['dataset'],self.payload['region']),(sd.DATASET,'san-diego'))
        self.assertEqual(len(self.profiles),143);self.assertEqual(self.payload['state'],{'id':'CA','name':'California'})
        self.assertTrue(self.payload['approved_for_source']);self.assertTrue(self.payload['approved_for_modeling'])
        for old in [self.roster,self.numerical]:self.assertFalse(old['approved_for_source']);self.assertFalse(old['approved_for_modeling'])
        self.assertFalse(self.payload['cohorts'][0]['allow_point_only'])
        models=self.payload['selection']['subject_models'];self.assertEqual(len(models),3)
        self.assertTrue(all(len(m['school_ids'])==141 for m in models.values()));self.assertEqual(sum(len(m['school_ids'])for m in models.values()),423)
        self.assertEqual(len(self.payload['sources']),15)

    def test_all_original_weighted_rates_exact_own_FRPM_and_strict_reference_namespaces(self):
        for key,p in self.profiles.items():
            link=self.links[key];self.assertEqual(p['ncessch'],key);self.assertEqual(p['identity_raw']['native_school_id'],link['native_school_id'])
            self.assertEqual((p['income'],p['enrollment'],p['low_income']),(link['income']['percentage'],link['income']['enrollment'],link['income']['eligible']))
            self.assertEqual(p['income'],100*p['low_income']/p['enrollment'])
            for s,outcome in p['outcomes'].items():
                original=link['subjects']['ES'][s];self.assertEqual(outcome['proficiency'],original['proficiency']);self.assertEqual(outcome['tested'],original['valid_scores'])
                ref=outcome['raw']['source_refs'];self.assertEqual(ref['member'],self.roster['raw_inputs']['assessment']['member'])
                self.assertEqual(ref['fields'],[self.roster['raw_inputs']['assessment']['header'][c]for c in ref['columns']])
                self.assertTrue(all(type(v)is int for v in ref['expected_grade_source_rows'].values()))
                if outcome['proficiency']is not None:
                    self.assertTrue(outcome['valid_score_evidence']['verified']);self.assertGreaterEqual(outcome['tested'],38)
                    self.assertEqual(outcome['proficiency'],100*original['proficient_count']/original['valid_scores'])

    def test_porter_nipaquay_stay_searchable_without_grade13_recovery(self):
        for key in ['063432011382','063432014617']:
            p=self.profiles[key];self.assertIsNotNone(p['income'])
            for o in p['outcomes'].values():
                self.assertIsNone(o['proficiency']);self.assertIsNone(o['tested']);self.assertIsNone(o['valid_score_evidence']);self.assertFalse(o['raw']['interval_availability'])
                self.assertTrue(o['raw']['missing_components_never_recovered_from13']);self.assertIsNotNone(o['raw']['Grade13_reference'])
        self.assertNotIn('063432005487',self.profiles)
        self.assertEqual(self.profiles['063432005459']['enrollment'],163)

    def test_compact_source_model_links_and_no_duplicated_raw_tables(self):
        self.assertNotIn('raw_inputs',self.payload);a=self.payload['source_audit']
        self.assertEqual(a['complete_source_reference']['sha256'],sd.model_audit.ROSTER_SHA);self.assertEqual(a['complete_numerical_reference']['sha256'],sd.NUMERICAL_SHA)
        self.assertEqual(a['count_definition_status']['eligible_subjects_with_verified_counts'],282)
        self.assertEqual(len(a['retained_outside_source_profiles']),42);self.assertEqual(len(a['retained_scope_exclusions']),32)
        self.assertTrue(a['release_basis']['all_model_members_have_conditional_intervals']);self.assertFalse(a['release_basis']['historical_audits_approved_for_modeling'])

    def test_native_count_interval_meaning_and_unknown_program_provider_geography(self):
        self.assertIn('smaller subject count only',sd.COUNT_NOTE);self.assertIn('never a paired',sd.MODEL_SCOPE)
        self.assertIn('maximum positive',sd.MODEL_SCOPE);self.assertIn('Census Day',sd.INCOME_DEFINITION)
        self.assertIn('CAA',self.payload['cohorts'][0]['standard']);self.assertIn('regular Smarter Balanced',self.payload['name'])
        self.assertNotIn('approval',self.payload['methodology']['summary'].lower())
        for p in self.profiles.values():self.assertNotIn('program',p);self.assertNotIn('latitude',p);self.assertNotIn('longitude',p)
        self.assertIn('Unclassified',' '.join(self.payload['methodology']['details']))

    def test_counts_missingness_income_identity_metadata_and_coherent_selection_mutations_reject(self):
        cases=[lambda p:p['schools'][0].update(income=0),lambda p:p['schools'][0].update(id='063432099999'),lambda p:p['schools'][0]['outcomes']['math'].update(tested=True),lambda p:p['schools'][0]['outcomes']['math'].update(tested=None),lambda p:p['source_audit']['release_basis'].update(all_model_members_have_conditional_intervals=False),lambda p:p.update(year=2024),lambda p:p.update(model_scope='national ranking'),lambda p:p['source_audit']['complete_source_reference'].update(sha256='0'*64),lambda p:p['selection']['directory_school_ids'].pop()]
        for f in cases:
            bad=copy.deepcopy(self.payload);f(bad);bad['selection']['sha256']=sd.roster_audit.fingerprint({k:v for k,v in bad['selection'].items()if k!='sha256'})
            with self.subTest(change=f),mock.patch.object(sd,'NORMALIZED_PAYLOAD_SHA',sd.roster_audit.fingerprint(bad)),self.assertRaises(ValueError):sd.validate(bad,bad)

    def test_current_source_and_model_semantics_cannot_repin_or_spoof_expected(self):
        bad=copy.deepcopy(sd.model_audit.POLICY);bad['models']='Drop influential schools'
        with mock.patch.object(sd.model_audit,'POLICY',bad),mock.patch.object(sd.model_audit,'NUMERIC_POLICY_SHA',sd.roster_audit.fingerprint(bad)),self.assertRaises(ValueError):sd.validate(self.payload,self.payload)
        for module,name,value in [(sd,'EXPECTED_N',{'math':140,'reading':141,'combined':141}),(sd,'COUNT_NOTE','Enrollment is a scored denominator'),(sd,'INCOME_LABEL','Household income'),(sd,'NUMERICAL_BYTES',float(sd.NUMERICAL_BYTES)),(sd.model_audit,'MIN_VALID_SCORES',10),(sd.model_audit,'SOURCE_IDENTITY_SHA','0'*64)]:
            with self.subTest(name=name),mock.patch.object(module,name,value),self.assertRaises(ValueError):sd.validate(self.payload,self.payload)

    def test_current_compact_provenance_comparator_and_normalization_helpers_bound(self):
        for module,name in [(sd,'same'),(sd,'outcome'),(sd,'build_snapshot'),(sd.model_audit,'source_references'),(sd.model_audit,'numeric_equal')]:
            with self.subTest(name=name),mock.patch.object(module,name,lambda *a,**k:True),self.assertRaises(ValueError):sd.validate(self.payload,self.payload)

    def test_changed_missing_every_linked_historical_file_rejects_before_SQL(self):
        original=Path.read_bytes
        targets=[sd.model_audit.ROSTER,sd.model_audit.SOURCE_CODE,sd.model_audit.SOURCE_TESTS,sd.model_audit.OUTPUT,ROOT/'scripts/audit_san_diego_models.py',ROOT/'tests/test_san_diego_models.py']
        for target in targets:
            def drift(path,t=target):return b'changed'if path==t else original(path)
            with self.subTest(file=target),mock.patch.object(Path,'read_bytes',drift),mock.patch.object(sd,'connect')as connect,self.assertRaises(ValueError):sd.validate_existing_namespace(self.payload,'unopened.sqlite',self.numerical,sd.EXTRACT)
            connect.assert_not_called()
        with mock.patch.object(Path,'read_bytes',side_effect=FileNotFoundError('source missing')),mock.patch.object(sd,'connect')as connect,self.assertRaises(FileNotFoundError):sd.validate_existing_namespace(self.payload,'unopened.sqlite',self.numerical,sd.EXTRACT)
        connect.assert_not_called()

    def test_standalone_empty_namespace_rejects_wrong_payload_and_numerical_before_connect(self):
        p=copy.deepcopy(self.payload);p['schools'][0]['outcomes']['math']['proficiency']+=1
        n=copy.deepcopy(self.numerical);n['models'][0]['results'][0]['high']+=1
        for payload,numeric in [(p,self.numerical),(self.payload,n)]:
            with mock.patch.object(sd,'connect')as connect,self.assertRaises(ValueError):sd.validate_existing_namespace(payload,'unopened.sqlite',numeric,sd.EXTRACT)
            connect.assert_not_called()
        with mock.patch.object(sd,'prepare_snapshot')as importer,self.assertRaises(ValueError):
            with mock.patch.object(sd,'NORMALIZED_PAYLOAD_SHA','0'*64):sd.prepare(database='unopened.sqlite',output=WORK/'unwritten')
        importer.assert_not_called();self.assertFalse((WORK/'unwritten').exists())

    def test_legal_other_California_dataset_same_school_and_foreign_namespace_theft(self):
        # Only manually seeded in-memory schema/ownership fixtures. No normalized
        # import, model fit or export is authorized/performed in this unit.
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
        db.executescript((ROOT/'scripts/schema.sql').read_text())
        key=self.payload['schools'][0]['id']
        db.execute("INSERT INTO dataset VALUES('other-ca','CA','Keep release','Keep population','ready')")
        db.execute("INSERT INTO source VALUES('other-source','other-ca','other.json','https://example.test',?,'2025')",('1'*64,))
        db.execute("INSERT INTO assessment_definition VALUES('other-assessment','CA','Other',2025,'ES','3','Keep standard','https://example.test')")
        db.execute("INSERT INTO economic_definition VALUES('other-income','Other','Keep definition','https://example.test')")
        db.execute("INSERT INTO school VALUES('other-ca',?,'Keep school','other','Keep district',NULL,NULL,'{}','other-source',1)",(key,))
        db.execute("INSERT INTO economic_observation VALUES('other-ca',?,2025,'other-income','Keep school',100,30,30,'Other','{}','other-source',1)",(key,))
        db.execute("INSERT INTO assessment_observation VALUES('other-ca',?,'other-assessment','math',40,100,'reported','{}','100','other-source',1)",(key,))
        db.execute("INSERT INTO model_run VALUES('other-model','other-ca','other-assessment','math','keep-method',?,'{}')",('2'*64,))
        db.execute("INSERT INTO model_result VALUES('other-model','other-ca',?,40,45,-1,-2,0)",(key,));db.commit()
        def rows():return {t:[tuple(r)for r in db.execute('SELECT *FROM '+t+' ORDER BY rowid')]for t in TABLES}
        class Connection:
            def execute(self,*args):return db.execute(*args)
            def close(self):pass
        before=rows()
        with mock.patch.object(sd,'connect',return_value=Connection()):sd.validate_existing_namespace(self.payload,':memory:',self.numerical,sd.EXTRACT)
        self.assertEqual(rows(),before)
        # A foreign-owned provenance ID inside the target namespace must block
        # the impending incremental import even when no target dataset exists.
        db.execute("INSERT INTO source VALUES(?,'other-ca','foreign.json','https://example.test',?,'2025')",(sd.DATASET+':foreign','3'*64));db.commit();corrupt=rows()
        with mock.patch.object(sd,'connect',return_value=Connection()),self.assertRaises(ValueError):sd.validate_existing_namespace(self.payload,':memory:',self.numerical,sd.EXTRACT)
        self.assertEqual(rows(),corrupt);db.close()


    def test_real_function_authorizer_and_code_contract_overrides_reject_before_SQL_or_output(self):
        forged=copy.deepcopy(self.payload);forged['schools'][0]['income']+=1
        attacks=[[(sd,'_validate_current_evidence',lambda payload,*args,**kwargs:payload['source_audit'])],
                 [(sd,'same',lambda *args:True),(sd.roster_audit,'code_contract',lambda *args:0),(sd,'_validate_current_evidence',lambda payload,*args,**kwargs:payload['source_audit'])],
                 [(sd,'_guard_current_bodies',lambda *args,**kwargs:None)],
                 [(sd.model_audit,'numeric_equal',lambda *args:True),(sd.roster_audit,'code_contract',lambda *args:0)]]
        from contextlib import ExitStack
        calls=[lambda:sd.validate(forged),lambda:sd.validate(forged,forged),lambda:sd.build(),
               lambda:sd.validate_existing_namespace(forged,'unopened.sqlite',self.numerical,sd.EXTRACT),
               lambda:sd.validate_canonical(forged,'unopened.sqlite',self.numerical,sd.EXTRACT),
               lambda:sd.validate_exports(forged,WORK/'unwritten',self.numerical),
               lambda:sd.prepare(database='unopened.sqlite',output=WORK/'unwritten')]
        for attack in attacks:
            with ExitStack()as stack:
                for module,name,value in attack:stack.enter_context(mock.patch.object(module,name,value))
                connect=stack.enter_context(mock.patch.object(sd,'connect'));importer=stack.enter_context(mock.patch.object(sd,'prepare_snapshot'))
                for call in calls:
                    with self.subTest(attack=[name for _,name,_ in attack],call=call),self.assertRaises(ValueError):call()
                connect.assert_not_called();importer.assert_not_called()
        self.assertFalse((WORK/'unwritten').exists())


if __name__=='__main__':unittest.main()
