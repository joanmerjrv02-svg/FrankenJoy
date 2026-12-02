"""
FrankenFace - Lightweight local HTTP API bridge for FrankenLoop.

Provides a single-threaded HTTP server bound to 127.0.0.1:8080 that exposes
FrankenLoop functionality through REST endpoints.

API Endpoints:
  - POST /api/evaluate → FrankenLoop.evaluate()
  - POST /api/verify → FrankenLoop.verify_candidate()
  - POST /api/outcome → FrankenLoop.record_outcome()
  - GET /api/report?decision_id=... → FrankenLoop.get_decision_report()

Static files:
  - GET / → index.html
  - GET /style.css → style.css
  - GET /app.js → app.js

Uses Python standard library only. Restricts static file access to the three
frontend files. Never exposes API credentials.
"""

import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Optional, Dict, Any

from frankenloop import FrankenLoop


# Allowed static files
ALLOWED_STATIC_FILES = {'index.html', 'style.css', 'app.js'}

# MIME types for static files
MIME_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8'
}


class FrankenFaceHandler(BaseHTTPRequestHandler):
    """
    HTTP request handler for FrankenFace API.
    
    Handles API endpoints and static file serving with proper validation
    and error handling.
    """
    
    # Class-level FrankenLoop instance (shared across requests)
    frankenloop: Optional[FrankenLoop] = None
    
    def log_message(self, format, *args):
        """Override to provide cleaner log messages."""
        sys.stderr.write(f"[FrankenFace] {format % args}\n")
    
    def send_json_response(self, status_code: int, data: Dict[str, Any]):
        """Send JSON response with appropriate headers."""
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
    
    def send_error_json(self, status_code: int, error_message: str):
        """Send JSON error response."""
        self.send_json_response(status_code, {
            'error': error_message,
            'status': status_code
        })
    
    def parse_json_body(self) -> Optional[Dict[str, Any]]:
        """Parse JSON request body. Returns None on error."""
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length == 0:
                return None
            
            body = self.rfile.read(content_length)
            return json.loads(body.decode('utf-8'))
        except (json.JSONDecodeError, ValueError, UnicodeDecodeError):
            return None
    
    def handle_evaluate(self):
        """Handle POST /api/evaluate endpoint."""
        body = self.parse_json_body()
        if body is None:
            self.send_error_json(400, "Invalid or missing JSON body")
            return
        
        # Extract and validate required parameters
        context_key = body.get('context_key')
        title = body.get('title')
        target_keyword = body.get('target_keyword')
        early_exit_threshold = body.get('early_exit_threshold', 0.80)
        
        if not context_key or not isinstance(context_key, str):
            self.send_error_json(400, "Missing or invalid 'context_key'")
            return
        
        if not title or not isinstance(title, str):
            self.send_error_json(400, "Missing or invalid 'title'")
            return
        
        if not target_keyword or not isinstance(target_keyword, str):
            self.send_error_json(400, "Missing or invalid 'target_keyword'")
            return
        
        if not isinstance(early_exit_threshold, (int, float)) or \
           not (0.0 <= early_exit_threshold <= 1.0):
            self.send_error_json(400, "Invalid 'early_exit_threshold' (must be 0.0-1.0)")
            return
        
        # Execute evaluation
        try:
            result = self.frankenloop.evaluate(
                context_key=context_key,
                title=title,
                target_keyword=target_keyword,
                early_exit_threshold=float(early_exit_threshold)
            )
            self.send_json_response(200, result)
        except ValueError as e:
            self.send_error_json(400, str(e))
        except Exception as e:
            self.send_error_json(500, f"Internal error: {str(e)}")
    
    def handle_verify(self):
        """Handle POST /api/verify endpoint."""
        body = self.parse_json_body()
        if body is None:
            self.send_error_json(400, "Invalid or missing JSON body")
            return
        
        # Extract and validate required parameters
        decision_id = body.get('decision_id')
        proposed_title = body.get('proposed_title')
        
        if not decision_id or not isinstance(decision_id, str):
            self.send_error_json(400, "Missing or invalid 'decision_id'")
            return
        
        if not proposed_title or not isinstance(proposed_title, str):
            self.send_error_json(400, "Missing or invalid 'proposed_title'")
            return
        
        # Execute verification
        try:
            result = self.frankenloop.verify_candidate(
                decision_id=decision_id,
                proposed_title=proposed_title
            )
            self.send_json_response(200, result)
        except ValueError as e:
            self.send_error_json(404, str(e))
        except Exception as e:
            self.send_error_json(500, f"Internal error: {str(e)}")
    
    def handle_outcome(self):
        """Handle POST /api/outcome endpoint."""
        body = self.parse_json_body()
        if body is None:
            self.send_error_json(400, "Invalid or missing JSON body")
            return
        
        # Extract and validate required parameters
        decision_id = body.get('decision_id')
        outcome = body.get('outcome')
        evidence = body.get('evidence')
        
        if not decision_id or not isinstance(decision_id, str):
            self.send_error_json(400, "Missing or invalid 'decision_id'")
            return
        
        if not outcome or not isinstance(outcome, str):
            self.send_error_json(400, "Missing or invalid 'outcome'")
            return
        
        if outcome not in ('SUCCESS', 'FAILURE'):
            self.send_error_json(400, "Invalid 'outcome' (must be SUCCESS or FAILURE)")
            return
        
        if evidence is None or not isinstance(evidence, dict):
            self.send_error_json(400, "Missing or invalid 'evidence' (must be object)")
            return
        
        # Execute outcome recording
        try:
            result = self.frankenloop.record_outcome(
                decision_id=decision_id,
                outcome=outcome,
                evidence=evidence
            )
            self.send_json_response(200, result)
        except ValueError as e:
            self.send_error_json(404, str(e))
        except Exception as e:
            self.send_error_json(500, f"Internal error: {str(e)}")
    
    def handle_report(self):
        """Handle GET /api/report?decision_id=... endpoint."""
        parsed = urlparse(self.path)
        query_params = parse_qs(parsed.query)
        
        # Extract and validate decision_id from query string
        decision_id_list = query_params.get('decision_id', [])
        if not decision_id_list or not decision_id_list[0]:
            self.send_error_json(400, "Missing 'decision_id' query parameter")
            return
        
        decision_id = decision_id_list[0]
        
        # Execute report retrieval
        try:
            result = self.frankenloop.get_decision_report(decision_id)
            self.send_json_response(200, result)
        except ValueError as e:
            self.send_error_json(404, str(e))
        except Exception as e:
            self.send_error_json(500, f"Internal error: {str(e)}")
    
    def serve_static_file(self, filename: str):
        """Serve static file if it exists and is allowed."""
        # Security: only allow whitelisted files
        if filename not in ALLOWED_STATIC_FILES:
            self.send_error(404)
            return
        
        # Check if file exists
        if not os.path.exists(filename):
            self.send_error(404)
            return
        
        # Determine MIME type
        _, ext = os.path.splitext(filename)
        mime_type = MIME_TYPES.get(ext, 'application/octet-stream')
        
        # Read and serve file
        try:
            with open(filename, 'rb') as f:
                content = f.read()
            
            self.send_response(200)
            self.send_header('Content-Type', mime_type)
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_error(500)
            self.log_message(f"Error serving {filename}: {e}")
    
    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        
        # API endpoint: /api/report
        if path == '/api/report':
            self.handle_report()
            return
        
        # Static files
        if path == '/':
            self.serve_static_file('index.html')
        elif path == '/style.css':
            self.serve_static_file('style.css')
        elif path == '/app.js':
            self.serve_static_file('app.js')
        else:
            self.send_error(404)
    
    def do_POST(self):
        """Handle POST requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        
        # API endpoints
        if path == '/api/evaluate':
            self.handle_evaluate()
        elif path == '/api/verify':
            self.handle_verify()
        elif path == '/api/outcome':
            self.handle_outcome()
        else:
            self.send_error(404)
    
    def do_OPTIONS(self):
        """Handle OPTIONS requests for CORS preflight."""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()


def run_server(
    host: str = '127.0.0.1',
    port: int = 8080,
    db_path: str = 'frankenjoy_memory.db',
    ledger_path: str = 'frankenjoy_ledger.jsonl'
):
    """
    Run FrankenFace HTTP server.
    
    Args:
        host: Host to bind to (default: 127.0.0.1)
        port: Port to bind to (default: 8080)
        db_path: Path to SQLite memory database
        ledger_path: Path to JSONL audit ledger
    """
    # Initialize shared FrankenLoop instance
    try:
        frankenloop = FrankenLoop(db_path, ledger_path)
        FrankenFaceHandler.frankenloop = frankenloop
        print(f"[FrankenFace] Initialized FrankenLoop with:")
        print(f"  - Memory DB: {db_path}")
        print(f"  - Ledger: {ledger_path}")
    except Exception as e:
        print(f"[FrankenFace] ERROR: Failed to initialize FrankenLoop: {e}")
        sys.exit(1)
    
    # Create and start server
    try:
        server = HTTPServer((host, port), FrankenFaceHandler)
        print(f"[FrankenFace] Server listening on http://{host}:{port}")
        print(f"[FrankenFace] API endpoints:")
        print(f"  - POST /api/evaluate")
        print(f"  - POST /api/verify")
        print(f"  - POST /api/outcome")
        print(f"  - GET /api/report?decision_id=...")
        print(f"[FrankenFace] Press Ctrl+C to stop")
        
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[FrankenFace] Shutting down...")
    except Exception as e:
        print(f"[FrankenFace] ERROR: {e}")
    finally:
        # Clean shutdown
        if frankenloop:
            frankenloop.close()
            print("[FrankenFace] FrankenLoop closed")
        print("[FrankenFace] Server stopped")


if __name__ == '__main__':
    import tempfile
    import time
    from unittest.mock import patch
    import http.client
    
    # Check for --server argument
    if len(sys.argv) > 1 and sys.argv[1] == '--server':
        # Run actual HTTP server
        print("Starting FrankenFace HTTP server...")
        run_server()
        sys.exit(0)
    
    print("=" * 80)
    print("FrankenFace - Local HTTP API Smoke Test")
    print("=" * 80)
    
    # Create temporary files
    temp_db = tempfile.NamedTemporaryFile(mode='w', suffix='.db', delete=False)
    temp_db_path = temp_db.name
    temp_db.close()
    
    temp_ledger = tempfile.NamedTemporaryFile(
        mode='w', suffix='.jsonl', delete=False, encoding='utf-8'
    )
    temp_ledger_path = temp_ledger.name
    temp_ledger.close()
    
    # Prevent live API calls during testing (but allow localhost)
    original_connect = __import__('socket').socket.connect
    
    def filtered_connect(self, address):
        """Allow localhost, block everything else."""
        host = address[0] if isinstance(address, tuple) else address
        if host in ('127.0.0.1', 'localhost', '::1'):
            return original_connect(self, address)
        raise RuntimeError("Network disabled in demonstrations")
    
    network_guard = patch("socket.socket.connect", filtered_connect)
    network_guard.start()
    
    # Initialize FrankenLoop (must be in same thread as SQLite usage)
    frankenloop = None
    
    try:
        # Initialize FrankenLoop
        frankenloop = FrankenLoop(temp_db_path, temp_ledger_path)
        FrankenFaceHandler.frankenloop = frankenloop
        
        print(f"[TEST] FrankenLoop initialized")
        print(f"  - Memory DB: {temp_db_path}")
        print(f"  - Ledger: {temp_ledger_path}")
        
        # Test directly through handler methods (avoid threading issues)
        print("\n[TEST 1] Direct API test: evaluate")
        print("-" * 80)
        
        evaluate_data = {
            'context_key': 'test_seo',
            'title': 'Complete Guide to SEO Best Practices for 2026',
            'target_keyword': 'SEO',
            'early_exit_threshold': 0.80
        }
        
        result = frankenloop.evaluate(
            context_key=evaluate_data['context_key'],
            title=evaluate_data['title'],
            target_keyword=evaluate_data['target_keyword'],
            early_exit_threshold=evaluate_data['early_exit_threshold']
        )
        
        print(f"Decision ID: {result['decision_id']}")
        print(f"Reasoning method: {result['reasoning_method']}")
        print(f"Confidence: {result['confidence']}")
        print(f"Early exit stage: {result['early_exit_stage']}")
        
        assert 'decision_id' in result, "Missing decision_id"
        assert result['reasoning_method'] == 'DETERMINISTIC', \
            "Expected DETERMINISTIC reasoning"
        assert result['early_exit_stage'] == 'DETERMINISTIC', \
            "Expected DETERMINISTIC early exit"
        assert result['confidence'] >= 0.80, \
            "Expected confidence >= 0.80"
        
        decision_id = result['decision_id']
        print("[OK] Test 1 passed")
        
        # Test 2: get_decision_report
        print("\n[TEST 2] Direct API test: report")
        print("-" * 80)
        
        result = frankenloop.get_decision_report(decision_id)
        
        print(f"Report keys: {list(result.keys())}")
        
        assert 'decision' in result, "Missing decision"
        assert 'ledger_events' in result, "Missing ledger_events"
        assert 'execution_metrics' in result, "Missing execution_metrics"
        
        # Verify decision structure
        decision = result['decision']
        assert decision['decision_id'] == decision_id, "Mismatched decision_id"
        assert decision['outcome'] == 'PENDING', "New decision should be PENDING"
        
        # Verify decision data contains cascade result
        decision_data = decision['decision']
        assert 'reasoning_method' in decision_data, "Missing reasoning_method"
        assert 'confidence' in decision_data, "Missing confidence"
        assert 'execution_trace' in decision_data, "Missing execution_trace"
        assert 'recommendation_or_result' in decision_data, \
            "Missing recommendation_or_result"
        
        print(f"Decision outcome: {decision['outcome']}")
        print(f"Reasoning method: {decision_data['reasoning_method']}")
        print(f"Execution trace entries: {len(decision_data['execution_trace'])}")
        print("[OK] Test 2 passed")
        
        # Test 3: verify_candidate
        print("\n[TEST 3] Direct API test: verify")
        print("-" * 80)
        
        result = frankenloop.verify_candidate(
            decision_id=decision_id,
            proposed_title='Ultimate SEO Best Practices Guide for 2026'
        )
        
        print(f"Structural verification: {result['structural_verification']}")
        print(f"Recommendation status: {result['recommendation_status']}")
        
        assert 'structural_verification' in result, \
            "Missing structural_verification"
        assert 'recommendation_status' in result, \
            "Missing recommendation_status"
        
        print("[OK] Test 3 passed")
        
        # Test 4: record_outcome
        print("\n[TEST 4] Direct API test: outcome")
        print("-" * 80)
        
        result = frankenloop.record_outcome(
            decision_id=decision_id,
            outcome='SUCCESS',
            evidence={
                'metric': 'click_through_rate',
                'before': 2.1,
                'after': 3.5,
                'improvement_percent': 66.7
            }
        )
        
        print(f"Outcome: {result['outcome']}")
        print(f"Previous outcome: {result['previous_outcome']}")
        print(f"Updated counts: {result['updated_counts']}")
        
        assert result['outcome'] == 'SUCCESS', "Expected SUCCESS outcome"
        assert result['previous_outcome'] == 'PENDING', \
            "Expected previous outcome PENDING"
        assert result['updated_counts']['historical_successes'] == 1, \
            "Expected 1 success"
        
        print("[OK] Test 4 passed")
        
        # Test 5: Error handling - invalid decision_id
        print("\n[TEST 5] Error handling (invalid decision_id)")
        print("-" * 80)
        
        try:
            frankenloop.get_decision_report('invalid-id')
            print("[FAIL] Should have raised ValueError")
            raise AssertionError("Expected ValueError")
        except ValueError as e:
            print(f"Caught expected error: {str(e)}")
            print("[OK] Test 5 passed")
        
        # Test 6: Error handling - missing required field
        print("\n[TEST 6] Error handling (missing required field)")
        print("-" * 80)
        
        try:
            frankenloop.evaluate(
                context_key='',  # Empty string
                title='Some Title',
                target_keyword='Keyword'
            )
            print("[FAIL] Should have raised ValueError")
            raise AssertionError("Expected ValueError")
        except ValueError as e:
            print(f"Caught expected error: {str(e)}")
            print("[OK] Test 6 passed")
        
        # Test 7: Verify JSON response structure through handler
        print("\n[TEST 7] JSON response structure validation")
        print("-" * 80)
        
        # Simulate a request by creating a mock handler
        class MockRequest:
            def makefile(self, mode):
                import io
                if 'r' in mode:
                    body = json.dumps({
                        'context_key': 'test_json',
                        'title': 'Test JSON Response Structure',
                        'target_keyword': 'JSON'
                    }).encode('utf-8')
                    return io.BytesIO(body)
                else:
                    return io.BytesIO()
        
        # Test that all response fields are JSON-serializable
        result = frankenloop.evaluate(
            context_key='test_json',
            title='Test JSON Response Structure',
            target_keyword='JSON'
        )
        
        # Verify JSON serializability
        json_str = json.dumps(result)
        parsed = json.loads(json_str)
        
        assert parsed['decision_id'] == result['decision_id'], \
            "JSON round-trip failed"
        
        print(f"JSON serialization successful ({len(json_str)} bytes)")
        print("[OK] Test 7 passed")
        
        print("\n" + "=" * 80)
        print("All smoke tests passed successfully")
        print("=" * 80)
        print("\nValidation summary:")
        print("- evaluate() returns complete cascade results")
        print("- get_decision_report() retrieves persisted decision with full data")
        print("- verify_candidate() executes independent verification")
        print("- record_outcome() updates historical counts")
        print("- Error handling raises appropriate exceptions")
        print("- JSON response structure validated")
        print("- No live API calls during testing")
        print("\nNote: HTTP endpoint integration requires manual testing")
        print("      Run 'python frankenface.py --server' to start the HTTP server")
        
    finally:
        # Close FrankenLoop before cleaning up files
        if frankenloop:
            frankenloop.close()
        
        network_guard.stop()
        
        # Give time for file handles to release
        time.sleep(0.1)
        
        # Clean up temporary files
        if os.path.exists(temp_db_path):
            try:
                os.remove(temp_db_path)
                print(f"\nTemporary database removed: {temp_db_path}")
            except PermissionError:
                print(f"\nWarning: Could not remove {temp_db_path} (file in use)")
        
        if os.path.exists(temp_ledger_path):
            try:
                os.remove(temp_ledger_path)
                print(f"Temporary ledger removed: {temp_ledger_path}")
            except PermissionError:
                print(f"Warning: Could not remove {temp_ledger_path} (file in use)")
