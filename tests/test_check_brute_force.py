import io
import unittest
import urllib.error
from unittest.mock import patch

from scripts import check_brute_force


class EvaluateTests(unittest.TestCase):
    def test_threshold_is_inclusive(self) -> None:
        alerts = check_brute_force.evaluate(
            {"203.0.113.1": 5}, {}, 15, 5, 24, 3.0
        )
        self.assertEqual(alerts[0]["reasons"], ["threshold"])
        self.assertEqual(
            check_brute_force.evaluate({"203.0.113.1": 4}, {}, 15, 5, 24, 3.0),
            [],
        )

    def test_spike_compares_current_count_with_scaled_historical_rate(self) -> None:
        alerts = check_brute_force.evaluate(
            {"203.0.113.1": 15}, {"203.0.113.1": 480}, 15, 5, 24, 3.0
        )
        self.assertEqual(alerts[0]["baseline_expected_in_window"], 5.0)
        self.assertEqual(alerts[0]["reasons"], ["threshold", "spike"])

    def test_new_ip_spike_is_twice_the_configured_threshold(self) -> None:
        below = check_brute_force.evaluate(
            {"203.0.113.1": 9}, {}, 15, 5, 24, 3.0
        )
        at_threshold = check_brute_force.evaluate(
            {"203.0.113.1": 10}, {}, 15, 5, 24, 3.0
        )
        self.assertEqual(below[0]["reasons"], ["threshold"])
        self.assertEqual(at_threshold[0]["reasons"], ["threshold", "spike"])


class PaginationTests(unittest.TestCase):
    def test_composite_aggregation_collects_more_than_one_thousand_ips(self) -> None:
        addresses = [f"ip-{index}" for index in range(1001)]
        pages = []
        for offset in range(0, len(addresses), 500):
            page_addresses = addresses[offset : offset + 500]
            page = {
                "aggregations": {
                    "source_ips": {
                        "buckets": [
                            {"key": {"source_ip": ip}, "doc_count": 1}
                            for ip in page_addresses
                        ]
                    }
                }
            }
            if offset + 500 < len(addresses):
                page["aggregations"]["source_ips"]["after_key"] = {
                    "source_ip": page_addresses[-1]
                }
            pages.append(page)

        with patch.object(
            check_brute_force, "search", side_effect=pages
        ) as search:
            result = check_brute_force.source_ip_counts(
                "http://localhost:9200", "start", "end"
            )

        self.assertEqual(len(result), 1001)
        self.assertTrue(all(count == 1 for count in result.values()))
        self.assertEqual(search.call_count, 3)
        self.assertEqual(
            search.call_args_list[1].args[1]["aggs"]["source_ips"]["composite"][
                "after"
            ],
            {"source_ip": "ip-499"},
        )


class SearchErrorTests(unittest.TestCase):
    def test_http_error_includes_elasticsearch_response_body(self) -> None:
        error = urllib.error.HTTPError(
            "http://localhost:9200/auth-logs/_search",
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"error":"query failed"}'),
        )
        with patch.object(
            check_brute_force.urllib.request, "urlopen", side_effect=error
        ):
            with self.assertRaisesRegex(RuntimeError, "HTTP 400.*query failed"):
                check_brute_force.search("http://localhost:9200", {})


if __name__ == "__main__":
    unittest.main()
