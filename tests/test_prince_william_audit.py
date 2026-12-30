import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import audit_prince_william as audit


class PrinceWilliamSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document=json.loads(audit.OUTPUT.read_text());cls.payload=audit.load_virginia()
        cls.links={r['school_id']:r for r in cls.document['roster_links']}
        cls.native={e['school_id']:e['raw'] for e in cls.document['raw_inputs']['native_profiles']['records']}

    def test_exact_whole_original_roster_and_same_year_native_cohorts(self):
        c=audit.validate(self.document,self.payload)
        self.assertEqual((c['directory_records'],c['operational_schools'],c['nonoperational_schools']),(99,98,1))
        self.assertEqual((c['native_profiles'],c['missing_native_profiles']),(95,4))
        self.assertEqual(c['native_grade_bands'],{'grade':82,'high':13,'mixed':0,'unclassified':0})
        self.assertEqual(c['operational_ccd_charter'],{'No':98});self.assertEqual(len(self.document['sources']),103)
        for band,n,usable in [('grade',82,81),('high',13,13),('mixed',0,0),('unclassified',0,0)]:
            self.assertEqual(self.document['cohorts'][band]['profiles'],n)
            for s in ['math','reading','combined']:self.assertEqual(self.document['cohorts'][band]['subjects'][s]['usable'],usable)
        self.assertFalse(self.document['approved_for_source']);self.assertFalse(self.document['approved_for_modeling'])
        self.assertEqual(self.document['scope'],'source_cohort_audit_only');self.assertNotIn('models',self.document)

    def test_complete_needed_headers_and_exact_omitted_demographic_row_inventories(self):
        raw=self.document['raw_inputs']
        for table,n,omits in [('directory',99,0),('membership',755,10090),('lunch',475,0),('lea_directory',1,0),('lea_membership',16,227)]:
            b=raw[table];self.assertEqual(len(b['records']),n);self.assertEqual(b['complete_district_inventory']['omitted_rows'],omits)
            self.assertEqual(len(b['complete_district_inventory']['omitted_source_ordinals']),omits)
            self.assertEqual(len(b['complete_district_inventory']['omitted_identity_population_inventory']),omits)
            for e in b['records']:
                self.assertIs(type(e['source_row']),int);self.assertEqual(set(e['raw']),set(b['header']))
                self.assertTrue(all(type(v)is str for v in e['raw'].values()))
        self.assertEqual(len(raw['native_profiles']['records']),95)
        self.assertEqual(raw['native_profiles']['source_inventory']['total_schools'],1812)
        self.assertEqual(len(raw['native_profiles']['source_inventory']['urls']),182)

    def test_full_authoritative_native_identity_no_division_duplication_or_name_join(self):
        e=next(e for e in self.document['raw_inputs']['directory']['records']if e['raw']['ST_SCHID']=='VA-075-0750330');r=e['raw']
        self.assertEqual(audit.ccd_identity(r),'0750330');self.assertEqual(audit.virginia.school_id(self.native['0750330']),'0750330')
        self.assertEqual(audit.ccd_identity(dict(r,SCH_NAME='Different display name')),'0750330')
        for k,v in [('ST_SCHID','VA-075-0330'),('ST_SCHID','VA-075-0750750330'),('ST_SCHID','VA-076-0750330'),('LEAID','5101260'),('FIPST','54'),('STATENAME','WEST VIRGINIA'),('SCHOOL_YEAR','2023-2024')]:
            with self.subTest(k=k),self.assertRaises(ValueError):audit.ccd_identity(dict(r,**{k:v}))

    def test_masked_grade_is_not_zero_or_recovered_from_reconciled_other_counts(self):
        row=self.links['0750730'];self.assertEqual(row['native_grade']['native_band'],'grade')
        self.assertIsNone(row['income']['percentage']);self.assertEqual(row['income']['reported_all_students'],379)
        self.assertEqual(row['native_grade']['missing_or_suppressed_grades'],['Pre-kindergarten'])
        grade=next(g for g in self.native['0750730']['grade_table']['rows']if g['label']=='Pre-kindergarten');self.assertEqual(grade['values'][1],'-')
        for s in ['math','reading','combined']:self.assertFalse(row['subjects'][s]['usable'])
        self.assertIsNotNone(row['subjects']['math']['native_rate'])
        # Even exact native ED plus non-ED totals cannot imply the masked grade.
        self.assertEqual(137+242,379);self.assertEqual(self.document['cohorts']['grade']['subjects']['combined']['exclusions'],{'math: At least one native same-year grade count is missing or suppressed; reading: At least one native same-year grade count is missing or suppressed':1})

    def test_own_september_ED_ratio_and_stale_percentage_denominator_preserved(self):
        r=self.links['0750330']['income'];self.assertEqual((r['reported_all_students'],r['verified_ed_count']),(818,227))
        self.assertEqual(r['percentage'],100*227/818);self.assertEqual(r['published_ed_percentage'],27.819);self.assertTrue(r['stale_display_percentage'])
        self.assertEqual(self.document['coverage']['stale_native_income_display_percentages'],64)
        for key,raw in self.native.items():
            r=audit.income_evidence(raw)
            if r['percentage']is not None:
                self.assertEqual(r['percentage'],100*r['verified_ed_count']/r['reported_all_students'])
                i=raw['grade_table']['years'].index('2024-2025');values=[audit.virginia.number(g['values'][i],integral=True)for g in raw['grade_table']['rows']if g['label']!='Total Enrollment']
                self.assertEqual(sum(values),r['reported_all_students'])

    def test_zero_status_missing_ED_complement_and_pct_remain_distinct(self):
        r=copy.deepcopy(self.native['0750330']);g=r['enrollment_subgroups'];g['3'].update(cnt='0',pct='0');g['18']['cnt']=g['5']['cnt']
        self.assertEqual(audit.income_evidence(r)['percentage'],0)
        for group,field in [('3','cnt'),('18','cnt'),('3','pct')]:
            bad=copy.deepcopy(r);bad['enrollment_subgroups'][group][field]='*';self.assertIsNone(audit.income_evidence(bad)['percentage'])
        bad=copy.deepcopy(r);bad['enrollment_subgroups']['3']['sch_yr']='2023'
        with self.assertRaises(ValueError):audit.income_evidence(bad)

    def test_whole_subject_passed_tables_rounding_and_Combined_do_not_average_grades(self):
        for key,raw in self.native.items():
            for s in ['math','reading']:
                a=raw['assessments'][s];i=a['years'].index('2024-2025')
                self.assertEqual(a['population'],'All Students');self.assertEqual(a['test'],'Mathematics'if s=='math'else'English Reading')
                if a['table_all_students']is not None:self.assertEqual(audit.virginia.number(a['table_all_students'][3+4*i-1]),audit.virginia.assessment_value(raw,s))
                self.assertIsNone(self.links[key]['subjects'][s]['valid_scores'])
            values=self.links[key]['subjects'];combo=values['combined']
            if combo['usable']:self.assertEqual(combo['native_rate'],(values['math']['native_rate']+values['reading']['native_rate'])/2)
        for field,value in [('population','Economically Disadvantaged'),('test','Algebra I')]:
            bad=copy.deepcopy(self.native['0750330']);bad['assessments']['math'][field]=value
            with self.assertRaises(ValueError):audit.virginia.assessment_value(bad,'math')

    def test_missing_operational_and_closed_directory_programs_retain_absence(self):
        missing=self.document['missing_native_profiles'];self.assertEqual({r['school_id']for r in missing},{'0750010','0750190','0750910','0750946'})
        for r in missing:
            self.assertFalse(r['ccd_membership']['present']);self.assertIsNone(r['ccd_membership']['total']);self.assertEqual(r['ccd_membership']['grade_values'],[])
            link=self.links[r['school_id']];self.assertIsNone(link['income']);self.assertFalse(link['subjects']['combined']['usable'])
        self.assertFalse(self.links['0750190']['operational'])
        self.assertTrue(all(self.links[k]['offered']['no_reported_grades']for k in ['0750010','0750910','0750946']))

    def test_all_count_roles_remain_unknown_and_enrollment_discrepancies_unassigned(self):
        c=self.document['coverage'];self.assertEqual((c['native_membership_sum'],c['ccd_membership_sum_for_native_profiles']),(90629,90242));self.assertEqual(c['native_ccd_membership_differences'],86)
        self.assertEqual(c['verified_valid_score_counts'],0);self.assertFalse(c['sampling_intervals_available'])
        for link in self.links.values():
            for s in link['subjects'].values():self.assertIsNone(s['valid_scores']);self.assertIsNone(s['sampling_variance']);self.assertFalse(s['sampling_interval_available'])

    def test_primary_native_SOL_VAAP_EOC_income_and_standards_evidence(self):
        definitions=self.document['raw_inputs']['definitions'];self.assertEqual(len(definitions['complete_workbook_worksheets']),8)
        self.assertEqual(sum(len(w['rows'])for w in definitions['complete_workbook_worksheets']),1026)
        self.assertEqual(len(definitions['original_native_profile_definitions']),95)
        for e in definitions['original_native_profile_definitions']:
            self.assertEqual(len(e['fragments']),5);self.assertEqual({f['label']for f in e['fragments']},{'assessment_scope','reading_population','math_population','fall_membership','individual_economic_status'})
            self.assertTrue(all(type(f['source_line'])is int for f in e['fragments']))
        text='\n'.join(e['html']for e in definitions['standards_2025']['lines']);self.assertIn('2023 Mathematics',text);self.assertIn('2024 English',text);self.assertIn('spring 2025',text.lower())
        self.assertIn('SOL plus VAAP',self.document['policy']['assessment']);self.assertIn('whole-subject',self.document['policy']['assessment'])

    def test_named_NOGRADES_center_note_does_not_allocate_students_or_certify_nonlisted_coverage(self):
        notes=self.document['named_CCD_note_evidence'];self.assertEqual(len(notes),1)
        self.assertEqual((notes[0]['worksheet'],notes[0]['source_row'],notes[0]['rule_id']),('Data Notes',501,'DGO-0020'))
        self.assertEqual(notes[0]['named_ncessch'],['510313000940','510313001302','510313002459'])
        self.assertFalse(self.document['nonlisted_attribution_coverage_certified']);self.assertFalse(self.document['valid_score_floor_certified'])
        for key in ['0750010','0750910','0750946']:
            self.assertFalse(self.links[key]['native_profile_present']);self.assertIsNone(self.links[key]['ccd_membership']['total'])

    def test_frozen_derived_and_source_scope_approvals_counts_types_fail_closed(self):
        mutations=[lambda d:d.update(approved_for_source=True),lambda d:d.update(approved_for_modeling=True),lambda d:d.update(year=2024),lambda d:d['coverage'].update(verified_valid_score_counts=81),lambda d:d['roster_links'][0]['subjects']['combined'].update(valid_scores=1),lambda d:d['cohorts']['grade'].update(profiles=81)]
        for change in mutations:
            bad=copy.deepcopy(self.document);change(bad)
            with self.assertRaises(ValueError):audit.validate(bad,self.payload)

    def test_raw_header_primary_identity_and_public_fingerprint_repins_cannot_self_authorize(self):
        mutations=[lambda d:d['raw_inputs']['directory'].update(header_source_row=1.),lambda d:d['raw_inputs']['directory']['records'][0].update(source_row=True),lambda d:d['raw_inputs']['directory']['records'][0]['raw'].update(NCESSCH='510313099999'),lambda d:d['raw_inputs']['definitions']['original_native_profile_definitions'][0]['fragments'][0].update(raw_markup='SOL only, exclude VAAP'),lambda d:d['raw_inputs']['membership']['complete_district_inventory']['omitted_source_ordinals'].pop(),lambda d:d['raw_inputs']['native_profiles']['records'][0]['raw']['enrollment_subgroups']['3'].update(cnt='0')]
        for change in mutations:
            bad=copy.deepcopy(self.document);change(bad)
            with mock.patch.object(audit,'RAW_INPUT_SHA',audit.fingerprint(bad['raw_inputs'])),mock.patch.object(audit,'DEFINITION_INPUT_SHA',audit.fingerprint(bad['raw_inputs']['definitions'])),mock.patch.object(audit,'ORIGINAL_IDENTITY_SHA',audit.original_identity_fingerprint(bad['raw_inputs'])),mock.patch.object(audit,'RUNTIME_CONTRACT_SHA',audit.fingerprint(audit.runtime_contract())),self.assertRaises(ValueError):audit.validate(bad,self.payload)

    def test_live_source_or_state_scientific_methods_cannot_silently_change(self):
        for module,name in [(audit,'income_evidence'),(audit,'reported_count'),(audit,'expected_sources'),(audit.virginia,'band_for'),(audit.virginia,'assessment_value')]:
            with self.subTest(name=name),mock.patch.object(module,name,return_value=0),self.assertRaises(ValueError):audit.validate(self.document,self.payload)

    def test_fresh_missing_changed_whole_original_and_secondary_evidence_required(self):
        original=audit.sha
        for target in [ROOT/audit.CCD_SOURCES['ccd_directory_2025']['path'],ROOT/audit.CCD_SOURCES['vdoe_standards_2025']['path'],ROOT/self.document['sources']['va-profile-0750330']['path']]:
            def drift(path,t=target):return '0'*64 if Path(path)==t else original(path)
            with self.subTest(path=target),mock.patch.object(audit,'sha',drift),self.assertRaises(ValueError):audit.validate(self.document,self.payload)
        with mock.patch.object(Path,'read_bytes',side_effect=FileNotFoundError('secondary missing')),self.assertRaises(FileNotFoundError):audit.validate(self.document,self.payload)
        bad=copy.deepcopy(self.payload);bad['profiles'][0]['raw']['name']='forged'
        with self.assertRaises(ValueError):audit.validate(self.document,bad)


if __name__=='__main__':unittest.main()
