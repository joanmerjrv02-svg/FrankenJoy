"""
FrankenLedger - Local, append-only JSON Lines event ledger for execution auditing.

Provides transparent execution tracking with tamper detection through SHA-256 hash chaining.

Audit mechanism only - not a replacement for FrankenMemory or Bayesian engine.

Limitations:
  - Single-process operation (no concurrent writes)
  - Hash chaining detects tampering but does not prevent complete chain rewriting
  - No external trusted checkpoint for absolute immutability
  - Truncation detection requires external record of expected sequence length
"""

import json
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Union


# Schema version for events
SCHEMA_VERSION = "1.0.0"

# Genesis hash for first event (SHA-256 of "FRANKENJOY_GENESIS")
GENESIS_HASH = hashlib.sha256("FRANKENJOY_GENESIS".encode('utf-8')).hexdigest()

# Fields to redact for security
SECRET_FIELDS = {
    'api_key', 'apikey', 'api-key', 'token', 'access_token', 'secret',
    'password', 'authorization', 'auth', 'credential', 'credentials',
    'private_key', 'privatekey', 'gemini_api_key', 'google_api_key'
}


class FrankenLedger:
    """
    Append-only JSONL event ledger with hash-chain integrity verification.
    
    Each event is linked to the previous event through SHA-256 hashing.
    Provides tamper detection (not prevention).
    """
    
    def __init__(self, ledger_path: str = "frankenjoy_ledger.jsonl"):
        """
        Initialize FrankenLedger.
        
        Args:
            ledger_path: Path to JSONL ledger file (default: frankenjoy_ledger.jsonl)
        """
        self.ledger_path = ledger_path
        self.last_sequence = None
        self.last_hash = None
        self._initialize_ledger()
    
    def _initialize_ledger(self):
        """
        Initialize ledger by reading existing events to establish current state.
        
        Verifies integrity on initialization.
        """
        try:
            with open(self.ledger_path, 'r', encoding='utf-8') as f:
                events = [json.loads(line.strip()) for line in f if line.strip()]
                
                if events:
                    # Verify integrity on initialization
                    verification = self._verify_chain(events)
                    if not verification['valid']:
                        raise ValueError(
                            f"Ledger corrupted at initialization: {verification['error']}"
                        )
                    
                    last_event = events[-1]
                    self.last_sequence = last_event['sequence_number']
                    self.last_hash = last_event['event_hash']
                else:
                    # Empty file - start fresh
                    self.last_sequence = None
                    self.last_hash = None
        except FileNotFoundError:
            # New ledger - will be created on first append
            self.last_sequence = None
            self.last_hash = None
    
    def append_event(
        self,
        event_type: str,
        payload: Dict[str, Any],
        decision_id: Optional[str] = None,
        context_key: Optional[str] = None
    ) -> str:
        """
        Append a new event to the ledger.
        
        Args:
            event_type: Type of event (e.g., DECISION_STARTED, ENGINE_EVALUATED)
            payload: Event data as dictionary
            decision_id: Optional decision identifier
            context_key: Optional context identifier
            
        Returns:
            event_id: Unique identifier for the appended event
            
        Raises:
            ValueError: If payload is not serializable or ledger is corrupted
            TypeError: If payload contains non-serializable objects
        """
        # Redact secrets from payload
        safe_payload = self._redact_secrets(payload)
        
        # Test serializability
        try:
            json.dumps(safe_payload)
        except (TypeError, ValueError) as e:
            raise TypeError(f"Payload not serializable: {e}")
        
        # Generate event ID
        event_id = str(uuid.uuid4())
        
        # Determine sequence number
        sequence_number = 1 if self.last_sequence is None else self.last_sequence + 1
        
        # Determine previous hash
        previous_hash = GENESIS_HASH if self.last_hash is None else self.last_hash
        
        # Build event (without event_hash)
        event = {
            "schema_version": SCHEMA_VERSION,
            "event_id": event_id,
            "sequence_number": sequence_number,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "decision_id": decision_id,
            "context_key": context_key,
            "payload": safe_payload,
            "previous_hash": previous_hash
        }
        
        # Calculate event hash
        event_hash = self._calculate_event_hash(event)
        event["event_hash"] = event_hash
        
        # Append to file
        try:
            with open(self.ledger_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(event, ensure_ascii=False) + '\n')
        except Exception as e:
            raise ValueError(f"Failed to append event: {e}")
        
        # Update state
        self.last_sequence = sequence_number
        self.last_hash = event_hash
        
        return event_id
    
    def read_events(
        self,
        decision_id: Optional[str] = None,
        context_key: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Read events from the ledger with optional filtering.
        
        Args:
            decision_id: Filter by decision ID (optional)
            context_key: Filter by context key (optional)
            
        Returns:
            List of events matching the filters
        """
        try:
            with open(self.ledger_path, 'r', encoding='utf-8') as f:
                events = [json.loads(line.strip()) for line in f if line.strip()]
        except FileNotFoundError:
            return []
        
        # Apply filters
        if decision_id is not None:
            events = [e for e in events if e.get('decision_id') == decision_id]
        
        if context_key is not None:
            events = [e for e in events if e.get('context_key') == context_key]
        
        return events
    
    def verify_integrity(self) -> Dict[str, Any]:
        """
        Verify the integrity of the entire ledger.
        
        Returns:
            Dictionary with:
              - valid: bool
              - total_events: int
              - error: str or None (description of first integrity failure)
              - failed_sequence: int or None (sequence number of first failure)
        """
        try:
            with open(self.ledger_path, 'r', encoding='utf-8') as f:
                events = [json.loads(line.strip()) for line in f if line.strip()]
        except FileNotFoundError:
            return {
                "valid": True,
                "total_events": 0,
                "error": None,
                "failed_sequence": None
            }
        except json.JSONDecodeError as e:
            return {
                "valid": False,
                "total_events": 0,
                "error": f"Invalid JSON: {e}",
                "failed_sequence": None
            }
        
        verification = self._verify_chain(events)
        verification["total_events"] = len(events)
        return verification
    
    def get_execution_metrics(
        self,
        decision_id: Optional[str] = None,
        context_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Aggregate execution metrics from events.
        
        Args:
            decision_id: Filter by decision ID (optional)
            context_key: Filter by context key (optional)
            
        Returns:
            Dictionary with aggregated metrics:
              - engine_executions: count by engine type
              - early_exits: count
              - llm_attempts: count
              - total_input_tokens: sum
              - total_output_tokens: sum
              - total_latency_ms: sum
              - provider_errors: count
              - decision_count: number of decisions
        """
        events = self.read_events(decision_id=decision_id, context_key=context_key)
        
        metrics = {
            "engine_executions": {},
            "early_exits": 0,
            "llm_attempts": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "total_latency_ms": 0,
            "provider_errors": 0,
            "decision_count": 0
        }
        
        # Track unique decisions
        decision_ids = set()
        
        for event in events:
            event_type = event.get('event_type')
            payload = event.get('payload', {})
            
            # Track unique decisions
            if event.get('decision_id'):
                decision_ids.add(event['decision_id'])
            
            # Engine executions
            if event_type == 'ENGINE_EVALUATED':
                engine = payload.get('engine', 'UNKNOWN')
                metrics['engine_executions'][engine] = \
                    metrics['engine_executions'].get(engine, 0) + 1
                
                # Add latency if available
                latency = payload.get('latency_ms')
                if isinstance(latency, (int, float)) and latency > 0:
                    metrics['total_latency_ms'] += latency
            
            # Early exits
            elif event_type == 'EARLY_EXIT':
                metrics['early_exits'] += 1
            
            # LLM attempts
            elif event_type == 'LLM_ATTEMPT':
                metrics['llm_attempts'] += 1
                
                # Token counts
                input_tokens = payload.get('input_tokens')
                output_tokens = payload.get('output_tokens')
                
                if isinstance(input_tokens, int) and input_tokens >= 0:
                    metrics['total_input_tokens'] += input_tokens
                
                if isinstance(output_tokens, int) and output_tokens >= 0:
                    metrics['total_output_tokens'] += output_tokens
                
                # Latency
                latency = payload.get('latency_ms')
                if isinstance(latency, (int, float)) and latency > 0:
                    metrics['total_latency_ms'] += latency
            
            # Provider errors
            elif event_type == 'ERROR':
                error_type = payload.get('error_type', '')
                if 'PROVIDER_ERROR' in error_type or '5xx' in error_type.lower():
                    metrics['provider_errors'] += 1
        
        metrics['decision_count'] = len(decision_ids)
        
        return metrics
    
    def _calculate_event_hash(self, event: Dict[str, Any]) -> str:
        """
        Calculate SHA-256 hash of an event.
        
        Args:
            event: Event dictionary (without event_hash field)
            
        Returns:
            Hexadecimal hash string
        """
        # Create canonical JSON (sorted keys, no whitespace)
        canonical = json.dumps(event, sort_keys=True, ensure_ascii=False)
        
        # Calculate SHA-256
        return hashlib.sha256(canonical.encode('utf-8')).hexdigest()
    
    def _verify_chain(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Verify the integrity of an event chain.
        
        Args:
            events: List of events to verify
            
        Returns:
            Dictionary with valid (bool), error (str or None), failed_sequence (int or None)
        """
        if not events:
            return {"valid": True, "error": None, "failed_sequence": None}
        
        previous_hash = GENESIS_HASH
        
        for i, event in enumerate(events):
            sequence = event.get('sequence_number')
            expected_sequence = i + 1
            
            # Check required fields
            required = ['schema_version', 'event_id', 'sequence_number', 
                       'timestamp_utc', 'event_type', 'payload', 
                       'previous_hash', 'event_hash']
            for field in required:
                if field not in event:
                    return {
                        "valid": False,
                        "error": f"Missing required field '{field}'",
                        "failed_sequence": sequence
                    }
            
            # Check sequence continuity
            if sequence != expected_sequence:
                return {
                    "valid": False,
                    "error": f"Sequence break: expected {expected_sequence}, got {sequence}",
                    "failed_sequence": sequence
                }
            
            # Check previous hash
            if event['previous_hash'] != previous_hash:
                return {
                    "valid": False,
                    "error": f"Previous hash mismatch at sequence {sequence}",
                    "failed_sequence": sequence
                }
            
            # Verify event hash
            event_copy = dict(event)
            stored_hash = event_copy.pop('event_hash')
            calculated_hash = self._calculate_event_hash(event_copy)
            
            if stored_hash != calculated_hash:
                return {
                    "valid": False,
                    "error": f"Event hash mismatch at sequence {sequence}",
                    "failed_sequence": sequence
                }
            
            # Update for next iteration
            previous_hash = stored_hash
        
        return {"valid": True, "error": None, "failed_sequence": None}
    
    def _redact_secrets(self, obj: Any) -> Any:
        """
        Recursively redact secret fields from an object.
        
        Args:
            obj: Object to redact (dict, list, or primitive)
            
        Returns:
            Redacted copy of the object
        """
        if isinstance(obj, dict):
            return {
                k: "[REDACTED]" if k.lower() in SECRET_FIELDS else self._redact_secrets(v)
                for k, v in obj.items()
            }
        elif isinstance(obj, list):
            return [self._redact_secrets(item) for item in obj]
        else:
            return obj


if __name__ == "__main__":
    import os
    import tempfile
    
    print("=" * 80)
    print("FrankenLedger - Demonstration")
    print("=" * 80)
    
    # Use temporary file that will be cleaned up
    temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False, encoding='utf-8')
    temp_path = temp_file.name
    temp_file.close()
    
    try:
        # Demo 1: Append and retrieve multiple events
        print("\n[DEMO 1] Append and retrieve multiple events")
        print("-" * 80)
        
        ledger = FrankenLedger(temp_path)
        
        event_id_1 = ledger.append_event(
            event_type="DECISION_STARTED",
            payload={"title": "Test Title", "keyword": "SEO"},
            decision_id="dec-001",
            context_key="seo_title"
        )
        
        event_id_2 = ledger.append_event(
            event_type="ENGINE_EVALUATED",
            payload={"engine": "DETERMINISTIC", "confidence": 0.85, "latency_ms": 15},
            decision_id="dec-001",
            context_key="seo_title"
        )
        
        event_id_3 = ledger.append_event(
            event_type="EARLY_EXIT",
            payload={"reason": "High confidence", "threshold": 0.80},
            decision_id="dec-001",
            context_key="seo_title"
        )
        
        all_events = ledger.read_events()
        print(f"Total events: {len(all_events)}")
        print(f"Event IDs: {[e['event_id'][:8] + '...' for e in all_events]}")
        print(f"Sequence numbers: {[e['sequence_number'] for e in all_events]}")
        
        assert len(all_events) == 3, "Should have 3 events"
        assert all_events[0]['event_type'] == "DECISION_STARTED"
        assert all_events[1]['event_type'] == "ENGINE_EVALUATED"
        assert all_events[2]['event_type'] == "EARLY_EXIT"
        print("[OK] Demo 1 passed: Multiple events appended and retrieved")
        
        # Demo 2: Preserve events across reopening
        print("\n[DEMO 2] Preserve events across reopening")
        print("-" * 80)
        
        # Close and reopen
        del ledger
        ledger_reopened = FrankenLedger(temp_path)
        
        events_after_reopen = ledger_reopened.read_events()
        print(f"Events after reopen: {len(events_after_reopen)}")
        
        assert len(events_after_reopen) == 3, "Events should persist"
        assert ledger_reopened.last_sequence == 3, "Last sequence should be preserved"
        print("[OK] Demo 2 passed: Events persist across reopening")
        
        # Append another event to verify continuation
        event_id_4 = ledger_reopened.append_event(
            event_type="DECISION_COMPLETED",
            payload={"final_confidence": 0.85},
            decision_id="dec-001",
            context_key="seo_title"
        )
        
        assert ledger_reopened.last_sequence == 4, "Sequence should continue correctly"
        print("[OK] Sequence continuation verified")
        
        # Demo 3: Verify a valid hash chain
        print("\n[DEMO 3] Verify valid hash chain")
        print("-" * 80)
        
        verification = ledger_reopened.verify_integrity()
        print(f"Valid: {verification['valid']}")
        print(f"Total events: {verification['total_events']}")
        print(f"Error: {verification['error']}")
        
        assert verification['valid'] is True, "Chain should be valid"
        assert verification['total_events'] == 4, "Should have 4 events"
        assert verification['error'] is None, "Should have no errors"
        print("[OK] Demo 3 passed: Valid hash chain verified")
        
        # Demo 4: Detect modification of an existing event
        print("\n[DEMO 4] Detect modification of existing event")
        print("-" * 80)
        
        # Tamper with the ledger file
        with open(temp_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Modify the second event's payload
        event_2 = json.loads(lines[1])
        original_payload = event_2['payload'].copy()
        event_2['payload']['confidence'] = 0.99  # Changed from 0.85
        lines[1] = json.dumps(event_2) + '\n'
        
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        # Verify - should detect tampering
        ledger_tampered = FrankenLedger.__new__(FrankenLedger)
        ledger_tampered.ledger_path = temp_path
        verification_tampered = ledger_tampered.verify_integrity()
        
        print(f"Valid: {verification_tampered['valid']}")
        print(f"Error: {verification_tampered['error']}")
        print(f"Failed sequence: {verification_tampered['failed_sequence']}")
        
        assert verification_tampered['valid'] is False, "Should detect tampering"
        assert verification_tampered['failed_sequence'] == 2, "Should fail at sequence 2"
        assert "hash mismatch" in verification_tampered['error'].lower(), "Should report hash mismatch"
        print("[OK] Demo 4 passed: Modification detected")
        
        # Restore original
        event_2['payload'] = original_payload
        lines[1] = json.dumps(event_2) + '\n'
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        # Demo 5: Detect removal of intermediate event
        print("\n[DEMO 5] Detect removal of intermediate event")
        print("-" * 80)
        
        # Remove the third event
        with open(temp_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        removed_line = lines[2]
        lines = lines[:2] + lines[3:]  # Remove index 2
        
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        # Verify - should detect removal
        verification_removed = ledger_tampered.verify_integrity()
        
        print(f"Valid: {verification_removed['valid']}")
        print(f"Error: {verification_removed['error']}")
        print(f"Failed sequence: {verification_removed['failed_sequence']}")
        
        assert verification_removed['valid'] is False, "Should detect removal"
        assert "hash mismatch" in verification_removed['error'].lower() or \
               "sequence break" in verification_removed['error'].lower(), "Should report break"
        print("[OK] Demo 5 passed: Event removal detected")
        
        # Restore - recreate valid ledger
        os.remove(temp_path)
        ledger_fresh = FrankenLedger(temp_path)
        
        for i in range(3):
            ledger_fresh.append_event(
                event_type=f"TEST_EVENT_{i}",
                payload={"index": i},
                decision_id="dec-002",
                context_key="test_context"
            )
        
        # Demo 6: Filter events by decision ID and context
        print("\n[DEMO 6] Filter events by decision ID and context")
        print("-" * 80)
        
        # Add events with different IDs and contexts
        ledger_fresh.append_event(
            event_type="DECISION_STARTED",
            payload={"title": "Title A"},
            decision_id="dec-003",
            context_key="context_a"
        )
        
        ledger_fresh.append_event(
            event_type="DECISION_STARTED",
            payload={"title": "Title B"},
            decision_id="dec-004",
            context_key="context_b"
        )
        
        ledger_fresh.append_event(
            event_type="ENGINE_EVALUATED",
            payload={"engine": "BAYESIAN"},
            decision_id="dec-003",
            context_key="context_a"
        )
        
        # Filter by decision_id
        dec_003_events = ledger_fresh.read_events(decision_id="dec-003")
        print(f"Events for dec-003: {len(dec_003_events)}")
        
        # Filter by context_key
        context_a_events = ledger_fresh.read_events(context_key="context_a")
        print(f"Events for context_a: {len(context_a_events)}")
        
        # Filter by both
        both_filter = ledger_fresh.read_events(decision_id="dec-003", context_key="context_a")
        print(f"Events for dec-003 AND context_a: {len(both_filter)}")
        
        assert len(dec_003_events) == 2, "Should have 2 events for dec-003"
        assert len(context_a_events) == 2, "Should have 2 events for context_a"
        assert len(both_filter) == 2, "Should have 2 events for both filters"
        print("[OK] Demo 6 passed: Filtering works correctly")
        
        # Demo 7: Aggregate execution metrics without duplicate counting
        print("\n[DEMO 7] Aggregate execution metrics")
        print("-" * 80)
        
        # Create new ledger with metric events
        os.remove(temp_path)
        ledger_metrics = FrankenLedger(temp_path)
        
        # Decision 1: Deterministic early exit
        ledger_metrics.append_event(
            "ENGINE_EVALUATED",
            {"engine": "DETERMINISTIC", "confidence": 0.90, "latency_ms": 12},
            decision_id="metric-001"
        )
        ledger_metrics.append_event(
            "EARLY_EXIT",
            {"stage": "DETERMINISTIC"},
            decision_id="metric-001"
        )
        
        # Decision 2: Bayesian, then LLM attempts
        ledger_metrics.append_event(
            "ENGINE_EVALUATED",
            {"engine": "BAYESIAN", "confidence": 0.45, "latency_ms": 8},
            decision_id="metric-002"
        )
        ledger_metrics.append_event(
            "LLM_ATTEMPT",
            {"model": "gemini-4", "input_tokens": 150, "output_tokens": 200, "latency_ms": 850},
            decision_id="metric-002"
        )
        ledger_metrics.append_event(
            "LLM_ATTEMPT",
            {"model": "gemini-3.8", "input_tokens": 150, "output_tokens": 180, "latency_ms": 620},
            decision_id="metric-002"
        )
        ledger_metrics.append_event(
            "ERROR",
            {"error_type": "PROVIDER_ERROR", "http_status": 503},
            decision_id="metric-002"
        )
        
        metrics = ledger_metrics.get_execution_metrics()
        
        print(f"Engine executions: {metrics['engine_executions']}")
        print(f"Early exits: {metrics['early_exits']}")
        print(f"LLM attempts: {metrics['llm_attempts']}")
        print(f"Total input tokens: {metrics['total_input_tokens']}")
        print(f"Total output tokens: {metrics['total_output_tokens']}")
        print(f"Total latency: {metrics['total_latency_ms']} ms")
        print(f"Provider errors: {metrics['provider_errors']}")
        print(f"Decision count: {metrics['decision_count']}")
        
        assert metrics['engine_executions']['DETERMINISTIC'] == 1
        assert metrics['engine_executions']['BAYESIAN'] == 1
        assert metrics['early_exits'] == 1
        assert metrics['llm_attempts'] == 2, "Should count 2 LLM attempts"
        assert metrics['total_input_tokens'] == 300, "150 * 2 attempts"
        assert metrics['total_output_tokens'] == 380, "200 + 180"
        assert metrics['provider_errors'] == 1
        assert metrics['decision_count'] == 2
        print("[OK] Demo 7 passed: Metrics aggregated correctly")
        
        # Demo 8: Reject invalid payloads and prevent credential persistence
        print("\n[DEMO 8] Reject invalid payloads and redact credentials")
        print("-" * 80)
        
        # Test non-serializable payload
        try:
            ledger_metrics.append_event(
                "TEST_EVENT",
                {"function": lambda x: x}  # Not serializable
            )
            assert False, "Should reject non-serializable payload"
        except TypeError as e:
            print(f"[OK] Non-serializable rejected: {str(e)[:50]}...")
        
        # Test credential redaction
        event_with_secret = ledger_metrics.append_event(
            "TEST_EVENT",
            {
                "api_key": "secret-12345",
                "gemini_api_key": "another-secret",
                "data": {"password": "hidden", "value": 42}
            },
            decision_id="sec-001"
        )
        
        secret_events = ledger_metrics.read_events(decision_id="sec-001")
        payload = secret_events[0]['payload']
        
        print(f"Payload after redaction: {payload}")
        
        assert payload['api_key'] == "[REDACTED]", "API key should be redacted"
        assert payload['gemini_api_key'] == "[REDACTED]", "Gemini key should be redacted"
        assert payload['data']['password'] == "[REDACTED]", "Nested password should be redacted"
        assert payload['data']['value'] == 42, "Normal values should be preserved"
        print("[OK] Demo 8 passed: Invalid payloads rejected, credentials redacted")
        
        # Demo 9: Refuse to append to corrupted ledger
        print("\n[DEMO 9] Refuse to append to corrupted ledger")
        print("-" * 80)
        
        # Corrupt the ledger
        with open(temp_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Tamper with an event hash
        corrupted_event = json.loads(lines[0])
        corrupted_event['event_hash'] = "0" * 64  # Invalid hash
        lines[0] = json.dumps(corrupted_event) + '\n'
        
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        
        # Try to initialize - should fail
        try:
            ledger_corrupted = FrankenLedger(temp_path)
            assert False, "Should refuse to initialize with corrupted ledger"
        except ValueError as e:
            print(f"[OK] Corrupted ledger rejected: {str(e)[:60]}...")
        
        print("[OK] Demo 9 passed: Corrupted ledger rejected")
        
        # Additional verification checks
        print("\n[VERIFICATION] Interface contract checks")
        print("-" * 80)
        
        # Recreate clean ledger
        os.remove(temp_path)
        ledger_final = FrankenLedger(temp_path)
        
        event_id = ledger_final.append_event(
            "VERIFICATION_COMPLETED",
            {"status": "TESTED"},
            decision_id="verify-001",
            context_key="verification"
        )
        
        # Verify event structure
        events = ledger_final.read_events()
        event = events[0]
        
        required_fields = [
            'schema_version', 'event_id', 'sequence_number', 'timestamp_utc',
            'event_type', 'decision_id', 'context_key', 'payload',
            'previous_hash', 'event_hash'
        ]
        
        for field in required_fields:
            assert field in event, f"Missing required field: {field}"
        
        # Verify genesis hash is correct
        assert event['previous_hash'] == GENESIS_HASH, "First event should use genesis hash"
        
        # Verify timestamp format
        try:
            datetime.fromisoformat(event['timestamp_utc'])
        except ValueError:
            assert False, "Invalid timestamp format"
        
        # Verify hash chain
        verification = ledger_final.verify_integrity()
        assert verification['valid'] is True, "Final verification should pass"
        
        print("[OK] All contract checks passed")
        
        print("\n" + "=" * 80)
        print("All demonstrations completed successfully")
        print("=" * 80)
        print("\nLimitations documented:")
        print("- Single-process operation (no concurrent write protection)")
        print("- Hash chaining detects tampering but cannot prevent complete rewriting")
        print("- No external trusted checkpoint for absolute immutability")
        print("- Truncation detection requires external length verification")
        
    finally:
        # Clean up temporary file
        if os.path.exists(temp_path):
            os.remove(temp_path)
            print(f"\nTemporary ledger removed: {temp_path}")
