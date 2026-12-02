"""
FrankenMemory - Persistent, local, evidence-based memory for FrankenJoy.

Maintains clear separation between:
  - Recorded recommendations (what was decided)
  - Structural verification (what rules passed)
  - Observed outcomes (what actually happened)

Learning integrity principle:
  Structural TESTED status ≠ observed SUCCESS
  High confidence ≠ observed SUCCESS
  Successful LLM response ≠ observed SUCCESS

Only explicit outcome evidence with SUCCESS or FAILURE increases historical counts.
"""

import sqlite3
import json
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any


class FrankenMemory:
    """
    Persistent memory for FrankenJoy decisions and outcomes.
    
    Stores:
      - Decision records (context, decision data, verification)
      - Observed outcomes (SUCCESS, FAILURE, or PENDING)
      - Historical counts (successes and failures by context)
    
    Uses SQLite with parameterized queries and transactions.
    """
    
    def __init__(self, db_path: str = "frankenjoy_memory.db"):
        """
        Initialize FrankenMemory with SQLite database.
        
        Args:
            db_path: Path to SQLite database file (default: frankenjoy_memory.db)
        """
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row  # Enable column access by name
        self._initialize_schema()
    
    def _initialize_schema(self):
        """
        Create database schema if it doesn't exist.
        
        Schema:
          - decisions table: stores all decision records
          - Indexes for efficient querying by context_key and decision_id
        """
        cursor = self.conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                decision_id TEXT PRIMARY KEY,
                context_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                decision_json TEXT NOT NULL,
                verification_json TEXT,
                outcome TEXT NOT NULL DEFAULT 'PENDING',
                outcome_evidence_json TEXT,
                CHECK (outcome IN ('PENDING', 'SUCCESS', 'FAILURE'))
            )
        """)
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_context_key 
            ON decisions(context_key)
        """)
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_outcome 
            ON decisions(outcome)
        """)
        
        self.conn.commit()
    
    def record_decision(
        self,
        context_key: str,
        decision: Dict[str, Any],
        verification: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Record a new decision with optional verification result.
        
        Args:
            context_key: Context identifier (e.g., "seo_title_recommendation")
            decision: Decision data as dictionary
            verification: Optional verification result as dictionary
            
        Returns:
            decision_id: Unique identifier for the recorded decision
            
        Note:
            New decisions always start with outcome=PENDING.
            Verification data (even if TESTED) does NOT increase success counts.
        """
        decision_id = str(uuid.uuid4())
        now_utc = datetime.now(timezone.utc).isoformat()
        
        decision_json = json.dumps(decision)
        verification_json = json.dumps(verification) if verification is not None else None
        
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO decisions (
                decision_id, context_key, created_at, updated_at,
                decision_json, verification_json, outcome
            ) VALUES (?, ?, ?, ?, ?, ?, 'PENDING')
        """, (decision_id, context_key, now_utc, now_utc, decision_json, verification_json))
        
        self.conn.commit()
        
        return decision_id
    
    def get_decision(self, decision_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a decision record by ID.
        
        Args:
            decision_id: Unique decision identifier
            
        Returns:
            Dictionary with decision record, or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM decisions WHERE decision_id = ?
        """, (decision_id,))
        
        row = cursor.fetchone()
        
        if row is None:
            return None
        
        return self._row_to_dict(row)
    
    def record_outcome(
        self,
        decision_id: str,
        outcome: str,
        evidence: Dict[str, Any]
    ) -> bool:
        """
        Record an observed outcome for a decision.
        
        Args:
            decision_id: Unique decision identifier
            outcome: Observed outcome (SUCCESS or FAILURE)
            evidence: Evidence supporting the outcome
            
        Returns:
            True if outcome was recorded, False if decision_id not found
            
        Raises:
            ValueError: If outcome is not SUCCESS or FAILURE
            
        Note:
            Only SUCCESS and FAILURE are allowed.
            PENDING is the default and cannot be explicitly set via this method.
            Repeated updates do NOT duplicate historical counts.
        """
        if outcome not in ('SUCCESS', 'FAILURE'):
            raise ValueError(f"Invalid outcome: {outcome}. Must be SUCCESS or FAILURE.")
        
        now_utc = datetime.now(timezone.utc).isoformat()
        evidence_json = json.dumps(evidence)
        
        cursor = self.conn.cursor()
        cursor.execute("""
            UPDATE decisions
            SET outcome = ?, outcome_evidence_json = ?, updated_at = ?
            WHERE decision_id = ?
        """, (outcome, evidence_json, now_utc, decision_id))
        
        self.conn.commit()
        
        # Return False if no rows were updated (decision_id not found)
        return cursor.rowcount > 0
    
    def get_historical_counts(self, context_key: str) -> Dict[str, int]:
        """
        Get historical success and failure counts for a context.
        
        Args:
            context_key: Context identifier
            
        Returns:
            Dictionary with:
              - historical_successes: Count of SUCCESS outcomes
              - historical_failures: Count of FAILURE outcomes
              
        Note:
            Only confirmed SUCCESS and FAILURE outcomes are counted.
            PENDING records are excluded.
            Each decision is counted exactly once.
            Repeated outcome updates do not inflate counts.
        """
        cursor = self.conn.cursor()
        
        # Count SUCCESS outcomes
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM decisions
            WHERE context_key = ? AND outcome = 'SUCCESS'
        """, (context_key,))
        successes = cursor.fetchone()['count']
        
        # Count FAILURE outcomes
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM decisions
            WHERE context_key = ? AND outcome = 'FAILURE'
        """, (context_key,))
        failures = cursor.fetchone()['count']
        
        return {
            "historical_successes": successes,
            "historical_failures": failures
        }
    
    def get_history(
        self,
        context_key: str,
        limit: int = 100
    ) -> list[Dict[str, Any]]:
        """
        Get historical decision records for a context.
        
        Args:
            context_key: Context identifier
            limit: Maximum number of records to return (default: 100)
            
        Returns:
            List of decision records, ordered by most recent first
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM decisions
            WHERE context_key = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (context_key, limit))
        
        rows = cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]
    
    def close(self):
        """
        Close the database connection.
        """
        self.conn.close()
    
    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """
        Convert a database row to a dictionary.
        
        Args:
            row: SQLite row object
            
        Returns:
            Dictionary with parsed JSON fields
        """
        return {
            "decision_id": row["decision_id"],
            "context_key": row["context_key"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "decision": json.loads(row["decision_json"]),
            "verification": json.loads(row["verification_json"]) if row["verification_json"] else None,
            "outcome": row["outcome"],
            "outcome_evidence": json.loads(row["outcome_evidence_json"]) if row["outcome_evidence_json"] else None
        }


if __name__ == "__main__":
    import os
    import tempfile
    
    print("=" * 80)
    print("FrankenMemory - Demonstration")
    print("=" * 80)
    
    # Use a temporary database that will be automatically removed
    temp_db = tempfile.NamedTemporaryFile(mode='w', suffix='.db', delete=False)
    temp_db_path = temp_db.name
    temp_db.close()
    
    try:
        # Demo 1: Newly recorded decision remains PENDING
        print("\n[DEMO 1] Newly recorded decision remains PENDING")
        print("-" * 80)
        
        memory = FrankenMemory(temp_db_path)
        
        decision_id_1 = memory.record_decision(
            context_key="seo_title_test",
            decision={
                "original_title": "Old Title",
                "proposed_title": "New Title with SEO Keywords",
                "target_keyword": "SEO"
            }
        )
        
        record_1 = memory.get_decision(decision_id_1)
        print(f"Decision ID: {decision_id_1}")
        print(f"Outcome: {record_1['outcome']}")
        
        assert record_1['outcome'] == 'PENDING', "New decision should be PENDING"
        print("✓ Demo 1 passed: New decision is PENDING")
        
        # Demo 2: Structural TESTED does not increase historical successes
        print("\n[DEMO 2] Structural TESTED does not increase historical successes")
        print("-" * 80)
        
        decision_id_2 = memory.record_decision(
            context_key="seo_title_test",
            decision={
                "original_title": "Title A",
                "proposed_title": "Title B with Keywords",
                "target_keyword": "Keywords"
            },
            verification={
                "structural_verification": "TESTED",
                "recommendation_status": "IMPROVED",
                "score_delta": 0.45
            }
        )
        
        counts_before = memory.get_historical_counts("seo_title_test")
        print(f"Historical successes (before): {counts_before['historical_successes']}")
        print(f"Historical failures (before): {counts_before['historical_failures']}")
        
        record_2 = memory.get_decision(decision_id_2)
        print(f"Verification: {record_2['verification']}")
        print(f"Outcome: {record_2['outcome']}")
        
        assert counts_before['historical_successes'] == 0, "TESTED verification should not increase successes"
        assert record_2['outcome'] == 'PENDING', "Decision with TESTED verification should still be PENDING"
        print("✓ Demo 2 passed: TESTED verification does not auto-succeed")
        
        # Demo 3: Explicit SUCCESS increases success count
        print("\n[DEMO 3] Explicit SUCCESS increases success count")
        print("-" * 80)
        
        success_recorded = memory.record_outcome(
            decision_id_2,
            outcome="SUCCESS",
            evidence={
                "metric": "click_through_rate",
                "before": 2.1,
                "after": 3.8,
                "improvement_percent": 81.0,
                "observation_period_days": 7
            }
        )
        
        assert success_recorded, "Outcome recording should succeed"
        
        counts_after_success = memory.get_historical_counts("seo_title_test")
        print(f"Historical successes (after): {counts_after_success['historical_successes']}")
        print(f"Historical failures (after): {counts_after_success['historical_failures']}")
        
        assert counts_after_success['historical_successes'] == 1, "SUCCESS should increase success count"
        assert counts_after_success['historical_failures'] == 0, "SUCCESS should not affect failure count"
        print("✓ Demo 3 passed: Explicit SUCCESS increases success count")
        
        # Demo 4: Explicit FAILURE increases failure count
        print("\n[DEMO 4] Explicit FAILURE increases failure count")
        print("-" * 80)
        
        decision_id_3 = memory.record_decision(
            context_key="seo_title_test",
            decision={
                "original_title": "Good Title",
                "proposed_title": "Bad Title",
                "target_keyword": "Test"
            }
        )
        
        failure_recorded = memory.record_outcome(
            decision_id_3,
            outcome="FAILURE",
            evidence={
                "metric": "bounce_rate",
                "before": 45.0,
                "after": 68.0,
                "degradation_percent": 51.1,
                "observation_period_days": 7
            }
        )
        
        assert failure_recorded, "Outcome recording should succeed"
        
        counts_after_failure = memory.get_historical_counts("seo_title_test")
        print(f"Historical successes: {counts_after_failure['historical_successes']}")
        print(f"Historical failures: {counts_after_failure['historical_failures']}")
        
        assert counts_after_failure['historical_successes'] == 1, "FAILURE should not affect success count"
        assert counts_after_failure['historical_failures'] == 1, "FAILURE should increase failure count"
        print("✓ Demo 4 passed: Explicit FAILURE increases failure count")
        
        # Demo 5: Repeated updates do not duplicate counts
        print("\n[DEMO 5] Repeated updates do not duplicate counts")
        print("-" * 80)
        
        counts_before_update = memory.get_historical_counts("seo_title_test")
        print(f"Counts before update: S={counts_before_update['historical_successes']}, F={counts_before_update['historical_failures']}")
        
        # Update the same decision again with different evidence
        memory.record_outcome(
            decision_id_2,
            outcome="SUCCESS",
            evidence={
                "metric": "click_through_rate",
                "before": 2.1,
                "after": 4.2,  # Updated value
                "improvement_percent": 100.0,
                "observation_period_days": 14  # Extended observation
            }
        )
        
        counts_after_update = memory.get_historical_counts("seo_title_test")
        print(f"Counts after update: S={counts_after_update['historical_successes']}, F={counts_after_update['historical_failures']}")
        
        assert counts_after_update['historical_successes'] == counts_before_update['historical_successes'], \
            "Repeated SUCCESS update should not duplicate count"
        print("✓ Demo 5 passed: Repeated updates do not duplicate counts")
        
        # Demo 6: Different context keys remain isolated
        print("\n[DEMO 6] Different context keys remain isolated")
        print("-" * 80)
        
        # Record decisions in a different context
        decision_id_4 = memory.record_decision(
            context_key="meta_description_test",
            decision={"type": "meta_description", "text": "Test meta description"}
        )
        
        memory.record_outcome(
            decision_id_4,
            outcome="SUCCESS",
            evidence={"engagement": "high"}
        )
        
        counts_context_1 = memory.get_historical_counts("seo_title_test")
        counts_context_2 = memory.get_historical_counts("meta_description_test")
        
        print(f"Context 'seo_title_test': S={counts_context_1['historical_successes']}, F={counts_context_1['historical_failures']}")
        print(f"Context 'meta_description_test': S={counts_context_2['historical_successes']}, F={counts_context_2['historical_failures']}")
        
        assert counts_context_2['historical_successes'] == 1, "New context should have 1 success"
        assert counts_context_2['historical_failures'] == 0, "New context should have 0 failures"
        assert counts_context_1['historical_successes'] == 1, "Original context should be unchanged"
        assert counts_context_1['historical_failures'] == 1, "Original context should be unchanged"
        print("✓ Demo 6 passed: Context keys remain isolated")
        
        # Demo 7: Data persists after closing and reopening
        print("\n[DEMO 7] Data persists after closing and reopening")
        print("-" * 80)
        
        counts_before_close = memory.get_historical_counts("seo_title_test")
        print(f"Counts before close: S={counts_before_close['historical_successes']}, F={counts_before_close['historical_failures']}")
        
        memory.close()
        
        # Reopen the database
        memory_reopened = FrankenMemory(temp_db_path)
        
        counts_after_reopen = memory_reopened.get_historical_counts("seo_title_test")
        print(f"Counts after reopen: S={counts_after_reopen['historical_successes']}, F={counts_after_reopen['historical_failures']}")
        
        assert counts_after_reopen == counts_before_close, "Counts should persist after close/reopen"
        
        # Verify specific decision record
        record_persisted = memory_reopened.get_decision(decision_id_2)
        assert record_persisted is not None, "Decision record should persist"
        assert record_persisted['outcome'] == 'SUCCESS', "Outcome should persist"
        assert record_persisted['outcome_evidence']['metric'] == 'click_through_rate', "Evidence should persist"
        
        print("✓ Demo 7 passed: Data persists after close/reopen")
        
        # Demo 8: Invalid outcomes and nonexistent IDs handled safely
        print("\n[DEMO 8] Invalid outcomes and nonexistent IDs handled safely")
        print("-" * 80)
        
        # Test invalid outcome
        try:
            memory_reopened.record_outcome(
                decision_id_2,
                outcome="MAYBE",  # Invalid
                evidence={"note": "uncertain"}
            )
            assert False, "Should have raised ValueError for invalid outcome"
        except ValueError as e:
            print(f"✓ Invalid outcome rejected: {e}")
        
        # Test nonexistent decision_id
        result = memory_reopened.record_outcome(
            "nonexistent-uuid-12345",
            outcome="SUCCESS",
            evidence={"note": "test"}
        )
        print(f"Nonexistent ID result: {result}")
        assert result is False, "Should return False for nonexistent decision_id"
        
        # Test get_decision with nonexistent ID
        missing = memory_reopened.get_decision("nonexistent-uuid-67890")
        print(f"Missing decision result: {missing}")
        assert missing is None, "Should return None for nonexistent decision_id"
        
        print("✓ Demo 8 passed: Invalid inputs handled safely")
        
        # Additional verification checks
        print("\n[VERIFICATION] Interface contract checks")
        print("-" * 80)
        
        # Verify get_history works
        history = memory_reopened.get_history("seo_title_test", limit=10)
        print(f"History records: {len(history)}")
        assert len(history) == 3, "Should have 3 records for seo_title_test"
        
        # Verify history is ordered by most recent first
        assert history[0]['created_at'] >= history[1]['created_at'], "History should be ordered by created_at DESC"
        
        # Verify all required fields are present
        required_fields = [
            "decision_id", "context_key", "created_at", "updated_at",
            "decision", "verification", "outcome", "outcome_evidence"
        ]
        for record in history:
            for field in required_fields:
                assert field in record, f"Missing required field: {field}"
        
        # Verify counts are compatible with Bayesian interface
        counts = memory_reopened.get_historical_counts("seo_title_test")
        assert isinstance(counts['historical_successes'], int), "historical_successes must be int"
        assert isinstance(counts['historical_failures'], int), "historical_failures must be int"
        assert counts['historical_successes'] >= 0, "historical_successes must be non-negative"
        assert counts['historical_failures'] >= 0, "historical_failures must be non-negative"
        
        print("✓ All contract checks passed")
        
        memory_reopened.close()
        
        print("\n" + "=" * 80)
        print("All demonstrations completed successfully")
        print("=" * 80)
        
    finally:
        # Clean up temporary database
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
            print(f"\nTemporary database removed: {temp_db_path}")
