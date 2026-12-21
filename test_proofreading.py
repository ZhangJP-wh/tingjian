import json
import unittest
from proofreading import apply_edits, proofread


class ProofTests(unittest.TestCase):
    def test_context_and_structure(self):
        source = '前文。' * 160 + '【00:01:00】 发言人 2\n问题的本制。' + '后文。' * 200
        prompts = []
        def ask(_, prompt):
            prompts.append(prompt)
            return '[["本制","本质"],["发言人","发言仁"]]'
        text, count, skipped = proofread(source,'标题','术语',ask,lambda _: None)
        self.assertEqual((text,count,skipped),(source.replace('本制','本质'),1,0))
        self.assertIn('前文：前文。',prompts[1])
        self.assertIn('后文：后文。',prompts[1])

    def test_reject_unsafe_changes(self):
        for old,new in [('增长','减少'),('今年','今年底'),('不对','部队'),('三十','三时'),
                        ('100','200'),('AI','UI')]:
            self.assertEqual(apply_edits(old,json.dumps([[old,new]])),(old,0))
        self.assertEqual(apply_edits('本制本制','[["本制","本质"]]'),('本制本制',0))
        self.assertEqual(apply_edits('张晓明','[["晓明","小明"]]', ['张晓明']),('张晓明',0))

    def test_invalid_response(self):
        self.assertEqual(proofread('原话','标题','',lambda *_:'改写全文',lambda _:None),('原话',0,1))
