import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audit_dekalb as dekalb


class DeKalbSourceAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(dekalb.OUTPUT.read_text())
        cls.snapshot = dekalb.load_state_snapshot()

    def test_original_population_individual_income_and_direct_published_rates(self):
        self.assertIn('EDC 644 ownership',self.document['policy']['identity'])
        self.assertIn('GA-644-#### / 644-####',self.document['policy']['identity'])
        coverage = dekalb.validate(self.document)
        self.assertEqual(coverage['directory_records'], 131)
        self.assertEqual(coverage['status'], {'Open':129,'Closed':2})
        self.assertEqual(coverage['prospective_grade_profiles'], 103)
        self.assertEqual(coverage['prospective_usable'], {'math':103,'reading':103,'combined':103})
        source = {e['source_row']: e['raw'] for e in self.document['raw_inputs']['assessment']['records']}
        for row in self.document['roster_links']:
            if not row['source_profile_eligible']:
                continue
            self.assertEqual(row['income']['percentage'], 100 * row['income']['reported_direct_certification'] / row['income']['reported_membership'])
            for subject in ['math', 'reading']:
                outcome = row['subjects'][subject]
                raw = source[outcome['source_row']]
                self.assertEqual(outcome['native_rate'], 100 * float(raw['ProficientOrAbove_percent']))
                self.assertEqual(raw['StateAssignedSchID'], row['native_school_id'][3:])
            self.assertEqual(row['subjects']['combined']['native_rate'],
                             (row['subjects']['math']['native_rate'] + row['subjects']['reading']['native_rate']) / 2)

    def test_primary_high_mixed_charter_and_virtual_records_are_preserved(self):
        coverage = self.document['coverage']
        self.assertEqual(coverage['operational_offered_scope'], {'ES':104,'HS':21,'mixed':4})
        self.assertEqual(set(coverage['primary_only_ids']), {'130174000635'})
        self.assertEqual(coverage['operational_CCD_charters'], {'No':121,'Yes':8})
        self.assertEqual(coverage['prospective_charters'], 7)
        charter = next(r for r in self.document['roster_links'] if r['school_id']=='130174004159')
        self.assertFalse(charter['source_profile_eligible'])
        self.assertEqual(charter['offered']['scope'], 'mixed')
        self.assertEqual(sum(r['source_profile_eligible'] and r['ccd_flags']['charter']=='Yes' for r in self.document['roster_links']),7)
        for entry in self.document['raw_inputs']['assessment']['records']:
            self.assertIn('SchVirtual', entry['raw'])
            self.assertIn('Flag_CutScoreChange_math', entry['raw'])

    def test_source_only_false_approvals_and_all_unverified_score_limits(self):
        self.assertEqual(self.document['scope'], 'source_cohort_audit_only')
        self.assertIs(self.document['approved_for_source'], False)
        self.assertIs(self.document['approved_for_modeling'], False)
        self.assertEqual(self.document['coverage']['model_results'], 0)
        self.assertFalse(self.document['coverage']['EOG_accelerated_EOC_population_certified'])
        for row in self.document['roster_links']:
            for result in row['subjects'].values():
                for field in ['tested', 'valid_scores', 'sampling_variance', 'low', 'high']:
                    self.assertIsNone(result[field])
                self.assertFalse(result['ten_valid_scored_floor_certified'])
                self.assertFalse(result['sampling_interval_available'])
        for field, value in [('approved_for_source', True), ('approved_for_modeling', True), ('year', True), ('scope', 'ready')]:
            bad = copy.deepcopy(self.document)
            bad[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                dekalb.derive(bad, self.snapshot)

    def test_complete_original_and_omitted_population_inventories(self):
        coverage = self.document['coverage']
        self.assertEqual((coverage['complete_original_records'], coverage['complete_original_typed_cells']), (28402,906008))
        self.assertEqual((coverage['original_records'], coverage['original_typed_cells']), (2717,82124))
        self.assertEqual(coverage['omitted_original_records'], 25685)
        for table in dekalb.TABLES:
            raw = self.document['raw_inputs'][table]
            omitted = self.document['raw_inputs']['omitted_original_populations'][table]
            kept = [e['source_row'] for e in raw['records']]
            rows = omitted['omitted_source_rows']
            self.assertEqual(len(set(kept + rows)), omitted['complete_original_records'])
            self.assertEqual(len(rows), omitted['omitted_records'])
            self.assertEqual(sum(x['records'] for x in omitted['omitted_population_counts']), len(rows))
            self.assertEqual(sum(len(x) for x in omitted['omitted_rows_by_original_identity'].values()), len(rows))
            self.assertRegex(omitted['complete_target_records_sha256'], r'^[a-f0-9]{64}$')

    def test_primary_georgia_definitions_and_no_inferred_attribution_clearance(self):
        evidence = self.document['source_definition_evidence']
        note = next(r for r in evidence['Georgia_original_notes'] if r['worksheet'] == 'Data Notes' and r['source_row'] == 129)
        self.assertIn('Medicaid income', note['raw'][9])
        self.assertIn('foster children', note['raw'][9])
        member = next(r for r in evidence['Georgia_original_notes'] if r['worksheet'] == 'CCD Membership Metadata')
        self.assertIn('state funded programs', ' '.join(str(v) for v in member['raw']))
        self.assertIn('outside programs', ' '.join(str(v) for v in member['raw']))
        self.assertEqual(evidence['exact_DeKalb_named_notes'], [])
        self.assertTrue(evidence['note_absence_does_not_certify_attribution'])
        self.assertEqual(self.document['coverage']['district_minus_reported_operational_enrollment'], 0)
        self.assertEqual(self.document['coverage']['native_only_ids'], [])

    def test_exact_identity_rejects_names_padding_foreign_state_and_year(self):
        raw = copy.deepcopy(self.document['raw_inputs']['directory']['records'][0]['raw'])
        for field, value in [('NCESSCH', raw['NCESSCH'][1:]), ('ST_SCHID', 'GA-644-194'),
                             ('LEAID', '1302550'), ('ST', 'TN'), ('SCHOOL_YEAR', '2023-2024')]:
            bad = dict(raw, **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                dekalb.ccd_identity(bad)

    def test_reported_count_types_masks_zeros_and_income_denominator(self):
        for value in [True, 1, 1.0, None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                dekalb.reported_count({'STUDENT_COUNT': value, 'DMS_FLAG': 'Reported'})
        for value in ['-1', '-9', '', '1.0', '>95']:
            self.assertIsNone(dekalb.reported_count({'STUDENT_COUNT': value, 'DMS_FLAG': 'Reported'}))
        self.assertEqual(dekalb.reported_count({'STUDENT_COUNT': '0', 'DMS_FLAG': 'Reported'}), 0)
        self.assertIsNone(dekalb.reported_count({'STUDENT_COUNT': '0', 'DMS_FLAG': 'Derived'}))
        total = {'source_row': 2, 'raw': {'STUDENT_COUNT': '100', 'DMS_FLAG': 'Reported'}}
        direct = {'source_row': 3, 'raw': {'STUDENT_COUNT': '0', 'DMS_FLAG': 'Reported',
            'DATA_GROUP': 'Direct Certification', 'TOTAL_INDICATOR': 'Education Unit Total', 'LUNCH_PROGRAM': 'Not Applicable'}}
        self.assertEqual(dekalb.income_evidence(total, direct)['percentage'], 0)
        direct['raw']['STUDENT_COUNT'] = '101'
        self.assertFalse(dekalb.income_evidence(total, direct)['usable'])
        direct['raw']['STUDENT_COUNT'] = '50'
        direct['raw']['DATA_GROUP'] = 'Free Lunch'
        with self.assertRaises(ValueError):
            dekalb.income_evidence(total, direct)

    def test_native_rate_masks_ranges_and_direct_precision(self):
        self.assertEqual(dekalb.exact_rate('.567'), 56.699999999999996)
        self.assertEqual(dekalb.exact_rate('0'), 0)
        self.assertEqual(dekalb.exact_rate('1'), 100)
        for value in ['', '-1', '.4-.5', '<.05', '>95', 'NaN', '1.01']:
            self.assertIsNone(dekalb.exact_rate(value), value)
        for value in [True, 0.5, None]:
            with self.assertRaises(ValueError):
                dekalb.exact_rate(value)

    def test_protected_or_positive_high_grade_never_becomes_lower_zero(self):
        profile = next(r for r in self.document['roster_links'] if r['source_profile_eligible'])
        inputs = self.document['raw_inputs']['membership']['records']
        by_row = {e['source_row']: e for e in inputs}
        total = by_row[profile['membership']['total_source_row']]
        grades = {g: by_row[i] for g, i in profile['membership']['grade_source_rows'].items()}
        for value, flag in [('1', 'Reported'), ('-1', 'Reported'), ('0', 'Suppressed')]:
            bad = copy.deepcopy(grades)
            bad['Grade 9'] = {'source_row': 2, 'raw': {'STUDENT_COUNT': value, 'DMS_FLAG': flag}}
            self.assertFalse(dekalb.membership_evidence(total, bad)['reconciled_pure_lower'])
        bad = copy.deepcopy(grades)
        bad['Grade 9'] = {'source_row': 2, 'raw': {'STUDENT_COUNT': '0', 'DMS_FLAG': 'Derived'}}
        self.assertTrue(dekalb.membership_evidence(total, bad)['reconciled_pure_lower'])

    def test_raw_headers_row_types_and_omission_loss_reject(self):
        changes = [lambda d: d['raw_inputs']['directory']['records'][0].update(source_row=True),
                   lambda d: d['raw_inputs']['directory']['records'][0].update(source_row=2.0),
                   lambda d: d['raw_inputs']['assessment']['header'].remove('ProficientOrAbove_percent'),
                   lambda d: d['raw_inputs']['planning']['record'].update(directory_source_row=1.0),
                   lambda d: d['raw_inputs']['omitted_original_populations']['assessment']['omitted_source_rows'].pop()]
        for change in changes:
            bad = copy.deepcopy(self.document)
            change(bad)
            with self.assertRaises(ValueError):
                dekalb.validate(bad, self.snapshot)

    def test_coherent_raw_schema_definition_identity_and_public_runtime_repins_fail(self):
        for kind in ['raw', 'schema', 'definition', 'identity']:
            bad = copy.deepcopy(self.document)
            inputs = bad['raw_inputs']
            if kind == 'raw':
                inputs['directory']['records'][0]['raw']['WEBSITE'] = 'https://forged.invalid/'
            elif kind == 'schema':
                inputs['assessment']['header'][0] = 'Wrong subject population'
            elif kind == 'definition':
                inputs['definitions']['ccd_state_notes_2025']['worksheets']['Data Notes']['records'][128]['raw'][9] = 'Direct certification is universal school-wide meal receipt.'
            else:
                inputs['directory']['records'][0]['raw']['NCESSCH'] = '130174099999'
            aliases = dict(RAW_INPUT_SHA=dekalb.fingerprint(inputs), ORIGINAL_SCHEMA_SHA=dekalb.schema_fingerprint(inputs),
                DEFINITION_INPUT_SHA=dekalb.fingerprint(inputs['definitions']), ORIGINAL_IDENTITY_SHA=dekalb.identity_fingerprint(inputs))
            with self.subTest(kind=kind), patch.multiple(dekalb, **aliases):
                with patch.object(dekalb, 'RUNTIME_CONTRACT_SHA', dekalb.fingerprint(dekalb.runtime_contract())):
                    with self.assertRaises(ValueError):
                        dekalb.validate(bad, self.snapshot)

    def test_current_policy_selector_year_and_public_pin_changes_fail_cached(self):
        for name, value in [('LEA', '1302550'), ('NATIVE_DISTRICT', '667'), ('YEAR', 2024),
                            ('POLICY_SHA', '0' * 64), ('RUNTIME_CONTRACT_SHA', '0' * 64),
                            ('RAW_INPUT_SHA', '0' * 64), ('DEFINITION_INPUT_SHA', '0' * 64)]:
            with self.subTest(name=name), patch.object(dekalb, name, value), self.assertRaises(ValueError):
                dekalb.validate(self.document, self.snapshot)
        for field, value in [('AssmtType', 'Alternate'), ('AssmtName', 'Georgia Milestones EOC'),
                             ('StudentGroup', 'Economically Disadvantaged'), ('GradeLevel', 'G03')]:
            selector = dict(dekalb.ASSESSMENT_SELECTOR, **{field: value})
            with self.subTest(field=field), patch.object(dekalb, 'ASSESSMENT_SELECTOR', selector), self.assertRaises(ValueError):
                dekalb.validate(self.document, self.snapshot)

    def test_missing_changed_secondary_inputs_reject_even_cached_snapshot(self):
        original_read = Path.read_bytes
        target = dekalb.ROOT / 'data/source/ccd-state-snapshots.json'
        def changed(path):
            return b'changed' if path == target else original_read(path)
        with patch.object(Path,'read_bytes',changed),self.assertRaises(ValueError):
            dekalb.validate(self.document,self.snapshot)
        def missing(path):
            if path == target: raise FileNotFoundError('Current secondary source missing')
            return original_read(path)
        with patch.object(Path,'read_bytes',missing),self.assertRaises(FileNotFoundError):
            dekalb.derive(self.document,self.snapshot)
        cached=copy.deepcopy(self.snapshot);cached['year']=2024
        with self.assertRaises(ValueError):dekalb.validate(self.document,cached)

    def test_all_current_whole_original_pins_are_required_on_cached_and_direct_replay(self):
        original_sha=dekalb.source_sha;original_stat=Path.stat
        for source in ['ccd_directory_2025','edc_2025','ccd_state_notes_2025','ga_all_students_crosscheck']:
            target=dekalb.ROOT/dekalb.SOURCES[source]['path']
            def changed(path):return '0'*64 if Path(path)==target else original_sha(path)
            with self.subTest(source=source),patch.object(dekalb,'source_sha',changed):
                with self.assertRaises(ValueError):dekalb.validate(self.document,self.snapshot)
                with self.assertRaises(ValueError):dekalb.derive(self.document)
            def missing(path,*args,**kwargs):
                if path==target:raise FileNotFoundError('Current complete original missing')
                return original_stat(path,*args,**kwargs)
            with self.subTest(missing=source),patch.object(Path,'stat',missing),self.assertRaises(FileNotFoundError):
                dekalb.validate(self.document,self.snapshot)
        self.assertEqual(dekalb.validate(self.document,self.snapshot)['prospective_grade_profiles'],103)

    def test_offline_source_replay_is_deterministic_and_writes_no_store_or_exports(self):
        before = dekalb.OUTPUT.read_bytes()
        self.assertEqual(dekalb.derive(self.document), dekalb.derive(self.document, self.snapshot))
        dekalb.validate(self.document)
        self.assertEqual(dekalb.OUTPUT.read_bytes(), before)
        self.assertFalse((dekalb.ROOT / 'data/dekalb').exists())
        self.assertNotIn('models', self.document)


if __name__ == '__main__':
    unittest.main()
