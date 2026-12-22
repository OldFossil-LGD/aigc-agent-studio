"""Regression guards for the 2026-12-21 fusion repairs."""
import re
import unittest
from pathlib import Path

from scripts.knowledge_routes import plan_context

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'references'


def read(name):
    return (REF / name).read_text(encoding='utf-8')


class FusionRepairTests(unittest.TestCase):
    def test_two_zone_format_is_optional_and_formal_contract_remains(self):
        text = read('generation-and-splice.md')
        self.assertNotIn('完整稿只分两区', text)
        self.assertIn('可选两区稿', text)
        self.assertIn('不得', text)
        self.assertIn('12 块', text)
        self.assertIn('13号', text)
        self.assertIn('15号', text)
        self.assertIn('verify_delivery_semantics.py', text)
        stage1 = read('stage1-delivery-entry.md')
        self.assertIn('opening-confirm.md', stage1)
        self.assertIn('preview-and-evidence.md', stage1)

    def test_scene_plates_are_human_review_only_under_asset_standard(self):
        text = read('scene-and-prop-plates.md')
        self.assertIn('studio 标准优先', text)
        self.assertIn('只作人审概念卡或可选参考', text)
        self.assertIn('不得替代 L1 平面图/L2 机位库', text)
        reg = read('asset-registry.md')
        self.assertIn('L1 平面图 ×1', reg)
        self.assertIn('L2 机位视图库', reg)
        self.assertIn('不替代', reg)

    def test_fight_effects_safety_and_external_references_are_resolved(self):
        fx = read('fight-pacing-effects-safety.md')
        for key in ('去水五律', '高危词', '强度三档 × 速度两档', '大出血过审动态开关不迁入 studio', 'libtv-moderation.md'):
            self.assertIn(key, fx)
        rev = read('fight-revision.md')
        self.assertNotIn('（接 §6 连续性八项）', rev)
        self.assertIn('fight-pacing-effects-safety.md', rev)
        self.assertIn('fight-craft.md` §6 连续性八项', rev)
        self.assertIn('fight-craft.md` §1 的四要件表', rev)
        craft = read('fight-craft.md')
        self.assertIn('角色动作档案', craft)
        self.assertIn('fight-pacing-effects-safety.md', craft)

    def test_false_machine_claims_are_downgraded_to_manual(self):
        spatial = read('spatial-blueprint.md')
        self.assertIn('当前脚本未实现“裸角度”机检', spatial)
        cov = read('coverage-and-staging.md')
        self.assertIn('当前没有对应 `audit_prompt.py` 机检', cov)
        light = read('light-and-sound-stage.md')
        self.assertIn('当前无对应机检', light)
        for name in ('spatial-blueprint.md', 'coverage-and-staging.md', 'light-and-sound-stage.md'):
            self.assertNotIn('肩入画/肩不入画” → WARN', read(name))

    def test_w04_w09_knowledge_present(self):
        fx = read('fight-pacing-effects-safety.md')
        for key in ('7–9', '16–22', '6–9', '耗时估算', '删空挥与重复交换'):
            self.assertIn(key, fx)
        rev = read('review-passes.md')
        for key in ('成片量化验收三把尺', '帧差', '音频突发比', '硬切点', '≥30 dB', '切点数应为 **写的镜数−1**'):
            self.assertIn(key, rev)

    def test_new_fight_doc_is_routed_by_feature(self):
        plan = plan_context(ROOT, 'prompt_only', ['fight'])
        self.assertEqual(plan['status'], 'PLAN_ONLY', plan.get('error'))
        paths = {row['path'] for row in plan['files']}
        self.assertIn('references/fight-pacing-effects-safety.md', paths)
        self.assertIn('references/fight-craft.md', paths)

    def test_run_sheet_station_and_duplicate_repairs(self):
        rs = read('run-sheet.md')
        self.assertNotIn('站 4 排完镜表', rs)
        self.assertIn('站 6 排完镜表', rs)
        self.assertEqual(rs.count('- **★ 参考与稿件状态（站 5 出图前）**'), 1)
        self.assertLess(rs.index('opening-confirm.md'), rs.index('### 站 1'))
        self.assertIn('fight-pacing-effects-safety.md', rs)

    def test_touched_docs_have_well_formed_tables(self):
        names = ('generation-and-splice.md', 'asset-registry.md', 'performance-depth.md',
                 'coverage-and-staging.md', 'scene-and-prop-plates.md', 'fight-pacing-effects-safety.md')
        for name in names:
            lines = read(name).splitlines()
            for i in range(len(lines) - 2):
                if all(lines[j].lstrip().startswith('|') for j in (i, i + 1, i + 2)):
                    self.assertFalse('---' in lines[i + 2] and '---' not in lines[i + 1],
                                     '%s malformed table at line %d' % (name, i + 1))


if __name__ == '__main__':
    unittest.main()
