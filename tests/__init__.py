"""Test package marker.

Pytest collects another module with the same basename (test_graph_routes.py) under
both tests/ and tests/api/. Making tests/ a package gives them distinct import
names (tests.test_graph_routes vs tests.api.test_graph_routes) and prevents
import-mismatch collection errors.
"""

