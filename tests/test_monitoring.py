import unittest

from qa import monitoring


class ScrubTests(unittest.TestCase):
    def test_strips_messages_request_details_and_extras(self):
        event = {
            'exception': {'values': [{'type': 'OperationalError', 'value': 'postgres://user:pw@host/db'}]},
            'request': {'method': 'POST', 'url': 'https://x/api/reviews?token=abc', 'data': {'note': 'customer'},
                        'cookies': {'qa_session': 's'}, 'headers': {'Cookie': 'qa_session=s'}},
            'extra': {'body': 'customer'},
            'user': {'email': 'a@b.c'},
        }
        out = monitoring._scrub(event, {})
        self.assertEqual(out['exception']['values'][0], {'type': 'OperationalError', 'value': ''})
        self.assertEqual(out['request'], {'method': 'POST', 'url': 'https://x/api/reviews'})
        self.assertNotIn('extra', out)
        self.assertNotIn('user', out)

    def test_off_without_dsn(self):
        self.assertFalse(monitoring.init('test') if not monitoring._enabled else False)


if __name__ == '__main__':
    unittest.main()
