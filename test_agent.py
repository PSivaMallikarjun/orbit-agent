import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from agent import transact


class AgentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = patch('agent.DB', Path(folder.name)/'test.db')
        db.start()
        self.addCleanup(db.stop)
        transact('init')

    def test_reinvest(self):
        transact('queue','a'*3000)
        transact('tick')
        self.assertEqual(transact()['balance'],20)
        transact('queue','Test text.')
        transact('tick')
        self.assertEqual(transact()['balance'],60)
        transact('tick')
        transact('init')
        transact('tick')
        self.assertEqual(transact()['balance'],80)
        self.assertEqual(transact()['done'],2)

    def test_controls(self):
        transact('pause')
        transact('queue','Example text.')
        transact('tick')
        self.assertEqual(transact()['done'],0)
        transact('resume')
        transact('tick')
        self.assertEqual(transact()['log'][0]['output'],'Example text.')
        self.assertEqual(transact('reset')['balance'],20)

    def test_margin(self):
        with self.assertRaises(ValueError):
            transact('queue','a'*4001)
