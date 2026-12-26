"""Run from the repository root with python3 -m unittest discover -s tests."""

import json
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

from app import metrics


class MetricsTest(unittest.TestCase):
    def test_prometheus_text_response(self):
        with metrics.ThreadingHTTPServer(('127.0.0.1', 0), metrics.MetricsHandler) as server:
            worker = threading.Thread(target=server.handle_request)
            worker.start()
            connection = HTTPConnection(*server.server_address, timeout=3)
            try:
                connection.request('GET', '/metrics')
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), 'text/plain; version=0.0.4; charset=utf-8')
                self.assertIn(b'xray_stats_up 0\n', response.read())
            finally:
                connection.close()
                worker.join(timeout=3)

    def test_traffic_counters(self):
        stats = [
            {'name': 'inbound>>>http-proxy>>>traffic>>>uplink', 'value': '12'},
            {'name': 'inbound>>>socks-proxy>>>traffic>>>downlink'},
            {'name': 'outbound>>>proxy-out>>>traffic>>>downlink', 'value': 1024},
            {'name': 'not-a-traffic-counter'},
        ]
        with patch.object(metrics.subprocess, 'check_output', return_value=json.dumps({'stat': stats})):
            result = metrics.collect().decode()
        self.assertIn('xray_stats_up 1\n', result)
        self.assertIn('xray_traffic_bytes_total{scope="inbound",tag="http-proxy",direction="uplink"} 12\n', result)
        self.assertIn('xray_traffic_bytes_total{scope="inbound",tag="socks-proxy",direction="downlink"} 0\n', result)
        self.assertIn('xray_traffic_bytes_total{scope="outbound",tag="proxy-out",direction="downlink"} 1024\n', result)
        self.assertNotIn('not-a-traffic-counter', result)
