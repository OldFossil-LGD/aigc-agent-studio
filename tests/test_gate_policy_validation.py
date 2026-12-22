"""Malformed link-grammar policy must fail closed, not pass or crash."""

import copy
import unittest

from scripts.production_capability_gate import evaluate
from tests.test_graph_integrity import build_plan


class GatePolicyValidationTests(unittest.TestCase):
    def setUp(self):
        self.plan = build_plan()

    def result(self, mutate):
        contract, assets, graph, prompts = copy.deepcopy(self.plan)
        mutate(graph)
        return evaluate(contract, assets, graph, prompts)

    def contract_result(self, mutate):
        contract, assets, graph, prompts = copy.deepcopy(self.plan)
        mutate(contract)
        return evaluate(contract, assets, graph, prompts)

    def test_malformed_delivery_fails_closed(self):
        for bad in ('x', [], 5, True):
            with self.subTest(delivery=bad):
                result = self.contract_result(lambda contract, value=bad: contract.__setitem__('delivery', value))
                self.assertEqual('FAIL', result['status'])
                self.assertIn('INVALID_DELIVERY', [f['code'] for f in result['failures']])

    def test_malformed_constraints_fail_closed(self):
        for bad in ('x', {}, 5):
            with self.subTest(constraints=bad):
                result = self.contract_result(lambda contract, value=bad: contract.__setitem__('constraints', value))
                self.assertEqual('FAIL', result['status'])
                self.assertIn('INVALID_CONSTRAINTS', [f['code'] for f in result['failures']])

    def test_invalid_terminal_nodes_fails_closed(self):
        for bad in ('final_composite', 5, None, {'a': 1}, [1], ['']):
            with self.subTest(terminal_nodes=bad):
                def mutate(graph, value=bad):
                    graph.setdefault('policy', {}).setdefault('link_grammar', {})['terminal_nodes'] = value
                result = self.result(mutate)
                self.assertEqual('FAIL', result['status'])
                self.assertIn('INVALID_TERMINAL_NODES', [f['code'] for f in result['failures']])

    def test_invalid_link_grammar_and_policy_fail_closed(self):
        for bad in ('x', [], 3, None):
            with self.subTest(link_grammar=bad):
                def mutate(graph, value=bad):
                    graph.setdefault('policy', {})['link_grammar'] = value
                result = self.result(mutate)
                self.assertEqual('FAIL', result['status'])
                self.assertIn('INVALID_LINK_GRAMMAR', [f['code'] for f in result['failures']])
        result = self.result(lambda graph: graph.__setitem__('policy', 'bad'))
        self.assertEqual('FAIL', result['status'])
        self.assertIn('INVALID_LINK_GRAMMAR', [f['code'] for f in result['failures']])

    def test_absent_terminal_nodes_uses_documented_default(self):
        result = self.result(lambda graph: graph['policy']['link_grammar'].pop('terminal_nodes'))
        self.assertEqual('PASS', result['status'])
        self.assertNotIn('INVALID_TERMINAL_NODES', [f['code'] for f in result['failures']])

    def test_empty_terminal_nodes_remains_a_failing_policy_not_a_default(self):
        result = self.result(lambda graph: graph['policy']['link_grammar'].__setitem__('terminal_nodes', []))
        self.assertEqual('FAIL', result['status'])
        self.assertIn('LINK_NO_DOWNSTREAM', [f['code'] for f in result['failures']])


if __name__ == '__main__':
    unittest.main()
