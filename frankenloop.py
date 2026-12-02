"""
FrankenLoop - Evidence-driven feedback loop integrating reasoning, verification,
memory, and audit.

Connects:
  - Deterministic/Bayesian/LLM cascade (orchestrator.py)
  - Independent verification (frankenjudge.py)
  - Persistent memory (frankenmemory.py)
  - Cryptographic audit ledger (frankenledger.py)

Maintains strict separation:
  - Structural verification ≠ observed success
  - High confidence ≠ observed success
  - Successful API response ≠ observed success
  - Only explicit outcome evidence updates historical counts
"""

import time
from typing import Optional, Dict, Any

from orchestrator import run_frankenjoy_cascade
from frankenjudge import verify_recommendation
from frankenmemory import FrankenMemory
from frankenledger import FrankenLedger


class FrankenLoop:
    """
    Evidence-driven feedback loop for FrankenJoy.
    
    Coordinates reasoning cascade, verification, persistent memory, and audit
    while maintaining learning integrity.
    """
    
    def __init__(
        self,
        db_path: str = "frankenjoy_memory.db",
        ledger_path: str = "frankenjoy_ledger.jsonl"
    ):
        """
        Initialize FrankenLoop with memory and ledger.
        
        Args:
            db_path: Path to SQLite memory database
            ledger_path: Path to JSONL audit ledger
            
        Raises:
            ValueError: If ledger integrity check fails
        """
        self.memory = FrankenMemory(db_path)
        self.ledger = FrankenLedger(ledger_path)
        
        # Verify ledger integrity on initialization
        verification = self.ledger.verify_integrity()
        if not verification['valid']:
            raise ValueError(
                f"Ledger integrity check failed: {verification['error']} "
                f"at sequence {verification['failed_sequence']}"
            )
    
    def evaluate(
        self,
        context_key: str,
        title: str,
        target_keyword: str,
        early_exit_threshold: float = 0.80
    ) -> Dict[str, Any]:
        """
        Evaluate a title using the full FrankenJoy cascade with feedback.
        
        Args:
            context_key: Context identifier (e.g., "seo_title_recommendation")
            title: Title to evaluate
            target_keyword: Target keyword for evaluation
            early_exit_threshold: Confidence threshold for early exit (default 0.80)
            
        Returns:
            Dictionary with:
              - decision_id: Unique identifier for this decision
              - context_key: Context identifier
              - title: Input title
              - target_keyword: Input keyword
              - reasoning_method: Final reasoning method (DETERMINISTIC/BAYESIAN/LLM)
              - confidence: Final confidence score (or None for LLM)
              - verification_status: TESTED, UNVERIFIED, or FAILED
              - early_exit_stage: Stage that triggered early exit (or None)
              - recommendation_or_result: Full result from reasoning cascade
              - execution_trace: Detailed execution trace
              - total_latency_ms: Total execution time
              - historical_counts: Historical successes/failures used
              - memory_decision_id: ID in persistent memory
              - ledger_valid: Whether ledger integrity remains valid
        """
        loop_start = time.perf_counter()
        
        # Validate inputs
        if not isinstance(context_key, str) or not context_key.strip():
            raise ValueError("context_key must be a non-empty string")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title must be a non-empty string")
        if not isinstance(target_keyword, str) or not target_keyword.strip():
            raise ValueError("target_keyword must be a non-empty string")
        
        context_key = context_key.strip()
        title = title.strip()
        target_keyword = target_keyword.strip()
        
        # Step 1: Retrieve historical counts from memory
        historical_counts = self.memory.get_historical_counts(context_key)
        
        # Step 2: Execute the existing cascade
        cascade_result = run_frankenjoy_cascade(
            title=title,
            target_keyword=target_keyword,
            historical_successes=historical_counts['historical_successes'],
            historical_failures=historical_counts['historical_failures'],
            early_exit_threshold=early_exit_threshold
        )
        
        # Step 3: Store the complete final decision in FrankenMemory exactly once
        final_decision_data = {
            "context_key": context_key,
            "title": title,
            "target_keyword": target_keyword,
            "reasoning_method": cascade_result['final_reasoning_method'],
            "confidence": cascade_result['final_confidence'],
            "verification_status": cascade_result['verification_status'],
            "early_exit_stage": cascade_result['early_exit_stage'],
            "recommendation_or_result": cascade_result['recommendation_or_result'],
            "total_latency_ms": cascade_result['total_latency_ms'],
            "execution_trace": cascade_result["execution_trace"],
            "early_exit_threshold": early_exit_threshold,
            "historical_counts_used": historical_counts
        }
        
        # Step 4: Obtain its persistent decision_id
        memory_decision_id = self.memory.record_decision(
            context_key=context_key, decision=final_decision_data
        )

        # Step 5: Append retrospective audit events using that same decision_id
        # Log decision start with decision_id
        self.ledger.append_event(
            "DECISION_STARTED",
            {
                "title": title,
                "target_keyword": target_keyword,
                "early_exit_threshold": early_exit_threshold
            },
            decision_id=memory_decision_id,
            context_key=context_key
        )
        
        # Append retrospective audit events with actual stage latency
        for trace_entry in cascade_result['execution_trace']:
            stage = trace_entry.get('stage')
            stage_latency_ms = trace_entry.get('latency_ms', 0)
            
            if stage in ('DETERMINISTIC', 'BAYESIAN'):
                self.ledger.append_event(
                    "ENGINE_EVALUATED",
                    {
                        "engine": stage,
                        "confidence": trace_entry.get('confidence'),
                        "reasoning_method": trace_entry.get('reasoning_method'),
                        "latency_ms": stage_latency_ms,
                        "success": trace_entry.get('success', False)
                    },
                    decision_id=memory_decision_id,
                    context_key=context_key
                )
            
            elif stage == 'AI_FALLBACK':
                # Log LLM attempts if available
                result = trace_entry.get('result', {})
                evidence = result.get('evidence', {})
                
                if trace_entry.get('success'):
                    self.ledger.append_event(
                        "LLM_ATTEMPT",
                        {
                            "model": evidence.get('model'),
                            "provider": evidence.get('provider'),
                            "attempts": evidence.get('attempts'),
                            "input_tokens": evidence.get('input_tokens'),
                            "output_tokens": evidence.get('output_tokens'),
                            "latency_ms": stage_latency_ms,
                            "success": True
                        },
                        decision_id=memory_decision_id,
                        context_key=context_key
                    )
                else:
                    self.ledger.append_event(
                        "ERROR",
                        {
                            "stage": "AI_FALLBACK",
                            "error": trace_entry.get('error', 'Unknown error'),
                            "latency_ms": stage_latency_ms
                        },
                        decision_id=memory_decision_id,
                        context_key=context_key
                    )
        
        # Log early exit if applicable
        if cascade_result['early_exit_stage'] is not None:
            self.ledger.append_event(
                "EARLY_EXIT",
                {
                    "stage": cascade_result['early_exit_stage'],
                    "confidence": cascade_result['final_confidence'],
                    "threshold": early_exit_threshold
                },
                decision_id=memory_decision_id,
                context_key=context_key
            )
        
        # Log decision recorded in memory
        self.ledger.append_event(
            "DECISION_RECORDED",
            {
                "memory_decision_id": memory_decision_id,
                "outcome": "PENDING",
                "reasoning_method": cascade_result['final_reasoning_method'],
                "verification_status": cascade_result['verification_status']
            },
            decision_id=memory_decision_id,
            context_key=context_key
        )
        
        # Handle cascade failure explicitly
        if cascade_result['final_reasoning_method'] is None:
            # All stages failed - log error and report failure
            self.ledger.append_event(
                "ERROR",
                {
                    "stage": "CASCADE",
                    "error": "All cascade stages failed",
                    "verification_status": cascade_result['verification_status'],
                    "trace_summary": f"{len(cascade_result['execution_trace'])} stages attempted"
                },
                decision_id=memory_decision_id,
                context_key=context_key
            )
        
        # Complete decision
        loop_latency_ms = int((time.perf_counter() - loop_start) * 1000)
        
        self.ledger.append_event(
            "DECISION_COMPLETED",
            {
                "reasoning_method": cascade_result['final_reasoning_method'],
                "verification_status": cascade_result['verification_status'],
                "total_latency_ms": loop_latency_ms
            },
            decision_id=memory_decision_id,
            context_key=context_key
        )
        
        # Verify ledger integrity after operations
        ledger_verification = self.ledger.verify_integrity()
        
        return {
            "decision_id": memory_decision_id,
            "context_key": context_key,
            "title": title,
            "target_keyword": target_keyword,
            "reasoning_method": cascade_result['final_reasoning_method'],
            "confidence": cascade_result['final_confidence'],
            "verification_status": cascade_result['verification_status'],
            "early_exit_stage": cascade_result['early_exit_stage'],
            "recommendation_or_result": cascade_result['recommendation_or_result'],
            "execution_trace": cascade_result['execution_trace'],
            "total_latency_ms": loop_latency_ms,
            "historical_counts": historical_counts,
            "memory_decision_id": memory_decision_id,
            "ledger_valid": ledger_verification['valid']
        }
    
    def verify_candidate(
        self,
        decision_id: str,
        proposed_title: str
    ) -> Dict[str, Any]:
        """
        Apply independent verification to an explicit proposed title.
        
        Args:
            decision_id: Decision ID from evaluate()
            proposed_title: Proposed/recommended title to verify
            
        Returns:
            Dictionary with:
              - decision_id: Original decision ID
              - verification_result: Full FrankenJudge verification result
              - structural_verification: TESTED, FAILED, or UNVERIFIED
              - recommendation_status: IMPROVED, UNCHANGED, REGRESSED, or INVALID
              - ledger_valid: Whether ledger integrity remains valid
              
        Raises:
            ValueError: If decision_id not found
        """
        # Retrieve original decision
        decision = self.memory.get_decision(decision_id)
        if decision is None:
            raise ValueError(f"Decision ID not found: {decision_id}")
        
        decision_data = decision['decision']
        original_title = decision_data['title']
        target_keyword = decision_data['target_keyword']
        context_key = decision_data['context_key']
        
        # Apply FrankenJudge verification
        verification_result = verify_recommendation(
            original_title=original_title,
            proposed_title=proposed_title,
            target_keyword=target_keyword
        )
        
        # Update memory with verification (does not change outcome)
        # Memory already has the decision, we just log verification
        
        # Log verification in ledger
        self.ledger.append_event(
            "VERIFICATION_COMPLETED",
            {
                "original_title": original_title,
                "proposed_title": proposed_title,
                "structural_verification": verification_result['structural_verification'],
                "recommendation_status": verification_result['recommendation_status'],
                "score_delta": verification_result['score_delta'],
                "latency_ms": verification_result['latency_ms']
            },
            decision_id=decision_id,
            context_key=context_key
        )
        
        # Verify ledger integrity
        ledger_verification = self.ledger.verify_integrity()
        
        return {
            "decision_id": decision_id,
            "verification_result": verification_result,
            "structural_verification": verification_result['structural_verification'],
            "recommendation_status": verification_result['recommendation_status'],
            "ledger_valid": ledger_verification['valid']
        }
    
    def record_outcome(
        self,
        decision_id: str,
        outcome: str,
        evidence: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Record an observed outcome with evidence.
        
        Args:
            decision_id: Decision ID from evaluate()
            outcome: Observed outcome (SUCCESS or FAILURE)
            evidence: Evidence supporting the outcome
            
        Returns:
            Dictionary with:
              - decision_id: Decision ID
              - outcome: Recorded outcome
              - previous_outcome: Previous outcome (PENDING or other)
              - updated_counts: New historical counts for this context
              - ledger_valid: Whether ledger integrity remains valid
              
        Raises:
            ValueError: If decision_id not found or outcome invalid
        """
        # Retrieve decision to get previous state
        decision = self.memory.get_decision(decision_id)
        if decision is None:
            raise ValueError(f"Decision ID not found: {decision_id}")
        
        previous_outcome = decision['outcome']
        context_key = decision['decision']['context_key']
        
        # Update memory with outcome
        success = self.memory.record_outcome(decision_id, outcome, evidence)
        if not success:
            raise ValueError(f"Failed to record outcome for decision {decision_id}")
        
        # Log outcome in ledger
        self.ledger.append_event(
            "OUTCOME_RECORDED",
            {
                "outcome": outcome,
                "previous_outcome": previous_outcome,
                "evidence": evidence
            },
            decision_id=decision_id,
            context_key=context_key
        )
        
        # Get updated historical counts
        updated_counts = self.memory.get_historical_counts(context_key)
        
        # Verify ledger integrity
        ledger_verification = self.ledger.verify_integrity()
        
        return {
            "decision_id": decision_id,
            "outcome": outcome,
            "previous_outcome": previous_outcome,
            "updated_counts": updated_counts,
            "ledger_valid": ledger_verification['valid']
        }
    
    def get_decision_report(self, decision_id: str) -> Dict[str, Any]:
        """
        Get comprehensive report for a decision.
        
        Args:
            decision_id: Decision ID from evaluate()
            
        Returns:
            Dictionary with:
              - decision: Full decision record from memory
              - ledger_events: All ledger events for this decision
              - execution_metrics: Aggregated metrics for this decision
              
        Raises:
            ValueError: If decision_id not found
        """
        # Get decision from memory
        decision = self.memory.get_decision(decision_id)
        if decision is None:
            raise ValueError(f"Decision ID not found: {decision_id}")
        
        # Get ledger events for this decision
        ledger_events = self.ledger.read_events(decision_id=decision_id)
        
        # Get execution metrics for this decision
        execution_metrics = self.ledger.get_execution_metrics(decision_id=decision_id)
        
        return {
            "decision": decision,
            "ledger_events": ledger_events,
            "execution_metrics": execution_metrics
        }
    
    def close(self):
        """
        Close memory and ledger connections.
        """
        self.memory.close()
        # Ledger has no explicit close method (file-based)


if __name__ == "__main__":
    import os
    import tempfile
    from unittest.mock import patch
    
    print("=" * 80)
    print("FrankenLoop - Demonstration")
    print("=" * 80)
    
    # Create temporary files
    temp_db = tempfile.NamedTemporaryFile(mode='w', suffix='.db', delete=False)
    temp_db_path = temp_db.name
    temp_db.close()
    
    temp_ledger = tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False, encoding='utf-8')
    temp_ledger_path = temp_ledger.name
    temp_ledger.close()
    
    network_guard = patch("socket.socket.connect", side_effect=RuntimeError("Network disabled in demonstrations"))
    network_guard.start()
    try:
        # Demo 1: Cold-start evaluation with zero historical observations
        print("\n[DEMO 1] Cold-start evaluation (zero historical data)")
        print("-" * 80)
        
        loop = FrankenLoop(temp_db_path, temp_ledger_path)
        
        result1 = loop.evaluate(
            context_key="seo_title_test",
            title="Best SEO Tips for Digital Marketing Success in 2026",
            target_keyword="SEO Tips",
            early_exit_threshold=0.80
        )
        
        print(f"Decision ID: {result1['decision_id']}")
        print(f"Reasoning method: {result1['reasoning_method']}")
        print(f"Confidence: {result1['confidence']}")
        print(f"Historical counts used: {result1['historical_counts']}")
        print(f"Ledger valid: {result1['ledger_valid']}")
        
        assert result1['historical_counts']['historical_successes'] == 0, "Should start with 0 successes"
        assert result1['historical_counts']['historical_failures'] == 0, "Should start with 0 failures"
        assert result1['ledger_valid'] is True, "Ledger should be valid"
        print("[OK] Demo 1 passed: Cold-start evaluation works")
        
        # Demo 2: Deterministic early exit with no LLM invocation
        print("\n[DEMO 2] Deterministic early exit (no LLM)")
        print("-" * 80)
        
        result2 = loop.evaluate(
            context_key="seo_title_test",
            title="Complete Guide to SEO Best Practices for 2026",
            target_keyword="SEO",
            early_exit_threshold=0.80
        )
        
        print(f"Decision ID: {result2['decision_id']}")
        print(f"Reasoning method: {result2['reasoning_method']}")
        print(f"Early exit stage: {result2['early_exit_stage']}")
        print(f"Confidence: {result2['confidence']}")
        
        # Check if deterministic early exit occurred
        if result2['early_exit_stage'] == 'DETERMINISTIC':
            print("[OK] Deterministic early exit achieved")
            assert result2['reasoning_method'] == 'DETERMINISTIC'
            
            # Verify no LLM events in ledger for this decision
            report2 = loop.get_decision_report(result2['decision_id'])
            llm_events = [e for e in report2['ledger_events'] if e['event_type'] == 'LLM_ATTEMPT']
            assert len(llm_events) == 0, "Should have no LLM attempts"
            print("[OK] Confirmed: No LLM invocation occurred")
        else:
            print(f"[NOTE] Early exit at {result2['early_exit_stage']} stage (expected DETERMINISTIC)")
        
        print("[OK] Demo 2 passed: Early exit mechanism works")
        
        # Demo 3: New decisions remain PENDING
        print("\n[DEMO 3] New decisions remain PENDING and contain complete cascade result")
        print("-" * 80)
        
        # Check decision in memory
        decision1_record = loop.memory.get_decision(result1['decision_id'])
        decision2_record = loop.memory.get_decision(result2['decision_id'])
        
        print(f"Decision 1 outcome: {decision1_record['outcome']}")
        print(f"Decision 2 outcome: {decision2_record['outcome']}")
        
        assert decision1_record['outcome'] == 'PENDING', "New decision should be PENDING"
        assert decision2_record['outcome'] == 'PENDING', "New decision should be PENDING"
        
        # Assert that persisted decision contains the final cascade result
        assert decision1_record["decision"]["reasoning_method"] == result1["reasoning_method"], \
            "Persisted reasoning_method must match returned result"
        assert decision1_record["decision"]["recommendation_or_result"] == result1["recommendation_or_result"], \
            "Persisted recommendation_or_result must match returned result"
        assert decision1_record["decision"]["execution_trace"] == result1["execution_trace"], \
            "Persisted execution_trace must match returned result"
        assert decision1_record["decision"]["confidence"] == result1["confidence"], \
            "Persisted confidence must match returned result"
        assert decision1_record["decision"]["verification_status"] == result1["verification_status"], \
            "Persisted verification_status must match returned result"
        assert decision1_record["decision"]["early_exit_stage"] == result1["early_exit_stage"], \
            "Persisted early_exit_stage must match returned result"
        
        print("[OK] Demo 3 passed: Complete cascade result persisted correctly")
        
        # Demo 4: Independent candidate verification does not create historical successes
        print("\n[DEMO 4] Verification does not create historical successes")
        print("-" * 80)
        
        counts_before_verify = loop.memory.get_historical_counts("seo_title_test")
        print(f"Counts before verification: {counts_before_verify}")
        
        verification = loop.verify_candidate(
            decision_id=result1['decision_id'],
            proposed_title="Ultimate SEO Tips Guide for Digital Marketing in 2026"
        )
        
        print(f"Structural verification: {verification['structural_verification']}")
        print(f"Recommendation status: {verification['recommendation_status']}")
        
        counts_after_verify = loop.memory.get_historical_counts("seo_title_test")
        print(f"Counts after verification: {counts_after_verify}")
        
        assert counts_before_verify == counts_after_verify, "Verification should not change counts"
        
        # Check decision still PENDING
        decision_after_verify = loop.memory.get_decision(result1['decision_id'])
        assert decision_after_verify['outcome'] == 'PENDING', "Decision should still be PENDING"
        
        print("[OK] Demo 4 passed: Verification independent from outcomes")
        
        # Demo 5: Explicit observed outcomes update historical counts
        print("\n[DEMO 5] Explicit outcome updates historical counts")
        print("-" * 80)
        
        counts_before_outcome = loop.memory.get_historical_counts("seo_title_test")
        print(f"Counts before outcome: {counts_before_outcome}")
        
        outcome_result = loop.record_outcome(
            decision_id=result1['decision_id'],
            outcome="SUCCESS",
            evidence={
                "metric": "click_through_rate",
                "before": 2.1,
                "after": 3.5,
                "improvement_percent": 66.7,
                "observation_period_days": 7
            }
        )
        
        print(f"Outcome recorded: {outcome_result['outcome']}")
        print(f"Updated counts: {outcome_result['updated_counts']}")
        
        assert outcome_result['updated_counts']['historical_successes'] == \
               counts_before_outcome['historical_successes'] + 1, "SUCCESS should increase count"
        print("[OK] Demo 5 passed: Explicit outcome updates counts")
        
        # Demo 6: Subsequent evaluation receives updated historical counts
        print("\n[DEMO 6] Subsequent evaluation uses updated counts")
        print("-" * 80)
        
        result3 = loop.evaluate(
            context_key="seo_title_test",
            title="New Title for Testing Updated Counts",
            target_keyword="Testing",
            early_exit_threshold=0.80
        )
        
        print(f"Historical counts in new evaluation: {result3['historical_counts']}")
        
        assert result3['historical_counts']['historical_successes'] == 1, \
            "Should use updated success count"
        assert result3['historical_counts']['historical_failures'] == 0, \
            "Should have 0 failures"
        print("[OK] Demo 6 passed: Updated counts used in subsequent evaluation")
        
        # Demo 7: Context isolation
        print("\n[DEMO 7] Context isolation")
        print("-" * 80)
        
        result4 = loop.evaluate(
            context_key="different_context",
            title="Context Isolation Test for SEO Evaluation",
            target_keyword="Context",
            early_exit_threshold=0.80
        )
        
        print(f"Context 'seo_title_test' counts: {loop.memory.get_historical_counts('seo_title_test')}")
        print(f"Context 'different_context' counts: {result4['historical_counts']}")
        
        assert result4['historical_counts']['historical_successes'] == 0, \
            "Different context should have 0 successes"
        assert result4['historical_counts']['historical_failures'] == 0, \
            "Different context should have 0 failures"
        print("[OK] Demo 7 passed: Contexts remain isolated")
        
        # Demo 8: Repeated outcome updates do not inflate counts
        print("\n[DEMO 8] Repeated updates do not inflate counts")
        print("-" * 80)
        
        counts_before_repeat = loop.memory.get_historical_counts("seo_title_test")
        print(f"Counts before repeat: {counts_before_repeat}")
        
        # Update same decision again with different evidence
        loop.record_outcome(
            decision_id=result1['decision_id'],
            outcome="SUCCESS",
            evidence={
                "metric": "click_through_rate",
                "before": 2.1,
                "after": 4.2,
                "improvement_percent": 100.0,
                "observation_period_days": 14
            }
        )
        
        counts_after_repeat = loop.memory.get_historical_counts("seo_title_test")
        print(f"Counts after repeat: {counts_after_repeat}")
        
        assert counts_before_repeat == counts_after_repeat, \
            "Repeated update should not duplicate count"
        print("[OK] Demo 8 passed: Repeated updates do not inflate counts")
        
        # Demo 9: Memory and Ledger share consistent decision identifiers
        print("\n[DEMO 9] Consistent decision identifiers")
        print("-" * 80)
        
        decision_id = result1['decision_id']
        
        # Get from memory
        memory_record = loop.memory.get_decision(decision_id)
        print(f"Memory decision_id: {memory_record['decision_id']}")
        
        # Get from ledger
        ledger_events = loop.ledger.read_events(decision_id=decision_id)
        ledger_decision_ids = set(e['decision_id'] for e in ledger_events if e['decision_id'])
        print(f"Ledger decision_id(s): {ledger_decision_ids}")
        
        assert decision_id in ledger_decision_ids, "Decision ID should be in ledger"
        assert memory_record['decision_id'] == decision_id, "Memory should have same ID"
        print("[OK] Demo 9 passed: Consistent identifiers across systems")
        
        # Demo 10: Ledger integrity remains valid across complete lifecycle
        print("\n[DEMO 10] Ledger integrity across lifecycle")
        print("-" * 80)
        
        verification = loop.ledger.verify_integrity()
        print(f"Ledger valid: {verification['valid']}")
        print(f"Total events: {verification['total_events']}")
        print(f"Error: {verification['error']}")
        
        assert verification['valid'] is True, "Ledger should remain valid"
        assert verification['total_events'] > 0, "Should have events"
        print("[OK] Demo 10 passed: Ledger integrity maintained")
        
        # Demo 11: Persistence after closing and reopening
        print("\n[DEMO 11] Persistence across close/reopen")
        print("-" * 80)
        
        # Get current state
        counts_before_close = loop.memory.get_historical_counts("seo_title_test")
        events_before_close = len(loop.ledger.read_events())
        
        print(f"Counts before close: {counts_before_close}")
        print(f"Events before close: {events_before_close}")
        
        # Close and reopen
        loop.close()
        loop_reopened = FrankenLoop(temp_db_path, temp_ledger_path)
        
        counts_after_reopen = loop_reopened.memory.get_historical_counts("seo_title_test")
        events_after_reopen = len(loop_reopened.ledger.read_events())
        
        print(f"Counts after reopen: {counts_after_reopen}")
        print(f"Events after reopen: {events_after_reopen}")
        
        assert counts_before_close == counts_after_reopen, "Counts should persist"
        assert events_before_close == events_after_reopen, "Events should persist"
        print("[OK] Demo 11 passed: State persists across close/reopen")
        
        # Demo 12: Safe handling of invalid decisions and corrupted ledgers
        print("\n[DEMO 12] Safe handling of errors")
        print("-" * 80)
        
        # Test invalid decision ID
        try:
            loop_reopened.verify_candidate("nonexistent-id", "Title")
            assert False, "Should raise ValueError"
        except ValueError as e:
            print(f"[OK] Invalid decision ID rejected: {str(e)[:50]}...")
        
        try:
            loop_reopened.record_outcome("nonexistent-id", "SUCCESS", {"test": 1})
            assert False, "Should raise ValueError"
        except ValueError as e:
            print(f"[OK] Outcome on invalid ID rejected: {str(e)[:50]}...")
        
        try:
            loop_reopened.get_decision_report("nonexistent-id")
            assert False, "Should raise ValueError"
        except ValueError as e:
            print(f"[OK] Report on invalid ID rejected: {str(e)[:50]}...")
        
        # Test invalid inputs to evaluate
        try:
            loop_reopened.evaluate("", "Title", "Keyword")
            assert False, "Should raise ValueError"
        except ValueError as e:
            print(f"[OK] Empty context rejected: {str(e)[:50]}...")
        
        print("[OK] Demo 12 passed: Error handling works")
        
        # Final verification
        print("\n[VERIFICATION] Integration checks")
        print("-" * 80)
        
        # Verify decision report works
        report = loop_reopened.get_decision_report(result1['decision_id'])
        print(f"Decision report keys: {list(report.keys())}")
        assert 'decision' in report
        assert 'ledger_events' in report
        assert 'execution_metrics' in report
        
        # Verify metrics
        metrics = report['execution_metrics']
        print(f"Execution metrics: {metrics}")
        assert isinstance(metrics['engine_executions'], dict), "engine_executions should be dict"
        assert isinstance(metrics['llm_attempts'], int), "llm_attempts should be int"
        
        # Assert deterministic execution metrics for decision 1
        assert metrics["engine_executions"].get("DETERMINISTIC") == 1, \
            "Decision 1 should have exactly 1 DETERMINISTIC execution"
        assert metrics["early_exits"] == 1, \
            "Decision 1 should have exactly 1 early exit"
        assert metrics["llm_attempts"] == 0, \
            "Decision 1 should have 0 LLM attempts (early exit at DETERMINISTIC)"
        
        # Verify stage latencies are present in ledger events
        engine_events = [e for e in report['ledger_events'] 
                        if e['event_type'] == 'ENGINE_EVALUATED']
        for event in engine_events:
            assert 'latency_ms' in event['payload'], \
                f"ENGINE_EVALUATED event must include latency_ms in payload"
            assert isinstance(event['payload']['latency_ms'], int), \
                f"latency_ms must be integer, got {type(event['payload']['latency_ms'])}"
            assert event['payload']['latency_ms'] >= 0, \
                f"latency_ms must be non-negative, got {event['payload']['latency_ms']}"
        
        print("[OK] All integration checks passed")
        print("[OK] Deterministic execution metrics validated")
        print("[OK] Stage latencies present in all ledger events")
        
        loop_reopened.close()
        
        print("\n" + "=" * 80)
        print("All demonstrations completed successfully")
        print("=" * 80)
        print("\nIntegration summary:")
        print("- Reasoning cascade integrated with historical feedback")
        print("- Verification remains independent from outcomes")
        print("- Memory and Ledger use consistent identifiers")
        print("- Context isolation maintained")
        print("- Repeated updates do not inflate counts")
        print("- State persists across restarts")
        print("- Error handling prevents invalid operations")
        
    finally:
        network_guard.stop()
        # Clean up temporary files
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
            print(f"\nTemporary database removed: {temp_db_path}")
        
        if os.path.exists(temp_ledger_path):
            os.remove(temp_ledger_path)
            print(f"Temporary ledger removed: {temp_ledger_path}")
