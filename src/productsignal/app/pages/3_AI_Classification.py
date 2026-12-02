"""
AI Classification Page for ProductSignal.

Classifies imported feedback using the SaaS Product Vibe and LLM.
"""

# Load environment variables from .env file FIRST, before any other imports
from dotenv import load_dotenv
load_dotenv()

import streamlit as st
from pathlib import Path
import sys
import time
from typing import Optional

# Add src to path for imports
src_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(src_path))

from productsignal.db.connection import check_database_health, get_connection
from productsignal.classification.service import classify_feedback, ClassificationError, UnusableFeedbackError, InvalidResponseError, ClassificationValidationError, TaxonomyValidationError
from productsignal.classification.repository import ClassificationRepository
from productsignal.product_context.repository import get_repository as get_product_repo
from productsignal.config import load_vibe_config, get_active_vibe
from productsignal.llm import create_provider
from productsignal.llm.base import LLMConnectionError, LLMTimeoutError, LLMResponseError


st.set_page_config(
    page_title="AI Classification - ProductSignal",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)


def render_sidebar():
    """Render sidebar with navigation and status."""
    with st.sidebar:
        st.title("📊 ProductSignal")
        st.caption("Customer Feedback Intelligence Platform")

        st.divider()

        # Database status
        health = check_database_health()
        if health["status"] == "healthy":
            st.success(f"🟢 Database: Connected ({health['table_count']} tables)")
        else:
            st.error(f"🔴 Database: {health['status']}")

        st.divider()

        # Active product
        if "active_product" in st.session_state and st.session_state.active_product:
            product = st.session_state.active_product
            st.info(f"**Active Project:** {product.name}")
            st.caption(f"Type: {product.product_type} → {product.category}")
            st.caption(f"Vibe: {product.vibe_key}")

            if st.button("🔄 Switch Project", use_container_width=True):
                st.session_state.active_product = None
                st.rerun()
        else:
            st.warning("⚠️ No active project")
            st.caption("Create or select a project in Product Context")


def check_active_product():
    """Check if there's an active product, show error if not."""
    if "active_product" not in st.session_state or not st.session_state.active_product:
        st.error("❌ No active project. Please create or select a project in Product Context first.")
        return False
    return True


def render_page_header():
    """Render page header."""
    st.title("🤖 AI Feedback Classification")
    st.subheader("Classify customer feedback using SaaS Product Vibe")

    st.markdown("""
    Transform raw feedback into structured classifications using Grok Cloud (xAI).
    Each record gets: category, sentiment, severity, intent, summary, confidence, and evidence quotes.
    """)


def render_classification_config(vibe):
    """Render classification configuration from vibe."""
    with st.expander("⚙️ Classification Configuration (from active Vibe)", expanded=False):
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Batch Size", vibe.classification.batch_size)
            st.metric("Max Retries", vibe.classification.max_retries)
        with col2:
            st.metric("Timeout (s)", vibe.classification.timeout_seconds)
            st.metric("Temperature", vibe.classification.temperature)
        with col3:
            st.metric("Confidence Threshold", f"{vibe.confidence_review_threshold:.0%}")
            st.metric("Categories", len(vibe.get_primary_categories()))

        st.caption("Modify these in `config/vibes/saas.yaml` and restart the app to apply changes.")


def get_unclassified_count(product_id: int, db_path: Optional[Path] = None) -> int:
    """Get count of feedback records without active classification."""
    with get_connection(db_path) as conn:
        row = conn.execute("""
            SELECT COUNT(*) as count
            FROM feedback f
            WHERE f.product_id = ?
              AND NOT EXISTS (
                  SELECT 1 FROM classifications c
                  WHERE c.feedback_id = f.feedback_id
                    AND c.classification_status = 'active'
                    AND c.product_id = f.product_id
              )
        """, (product_id,)).fetchone()
        return row["count"]


def get_classification_stats(product_id: int, db_path: Optional[Path] = None) -> dict:
    """Get classification statistics for the product."""
    with get_connection(db_path) as conn:
        # Total feedback
        total = conn.execute("SELECT COUNT(*) as c FROM feedback WHERE product_id = ?", (product_id,)).fetchone()["c"]
        
        # Classified
        classified = conn.execute("""
            SELECT COUNT(DISTINCT c.feedback_id) as c
            FROM classifications c
            WHERE c.product_id = ? AND c.classification_status = 'active'
        """, (product_id,)).fetchone()["c"]
        
        # Needs review
        needs_review = conn.execute("""
            SELECT COUNT(*) as c
            FROM classifications c
            WHERE c.product_id = ? AND c.classification_status = 'active' AND c.needs_review = 1
        """, (product_id,)).fetchone()["c"]
        
        # Category distribution
        cat_rows = conn.execute("""
            SELECT c.primary_category, COUNT(*) as count
            FROM classifications c
            WHERE c.product_id = ? AND c.classification_status = 'active'
            GROUP BY c.primary_category
            ORDER BY count DESC
        """, (product_id,)).fetchall()
        
        # Sentiment distribution
        sent_rows = conn.execute("""
            SELECT c.sentiment, COUNT(*) as count
            FROM classifications c
            WHERE c.product_id = ? AND c.classification_status = 'active'
            GROUP BY c.sentiment
        """, (product_id,)).fetchall()
        
        # Confidence stats
        conf_row = conn.execute("""
            SELECT AVG(confidence) as avg_conf, MIN(confidence) as min_conf, MAX(confidence) as max_conf
            FROM classifications
            WHERE product_id = ? AND classification_status = 'active' AND confidence IS NOT NULL
        """, (product_id,)).fetchone()
        
        return {
            "total_feedback": total,
            "classified": classified,
            "unclassified": total - classified,
            "needs_review": needs_review,
            "category_distribution": {r["primary_category"]: r["count"] for r in cat_rows},
            "sentiment_distribution": {r["sentiment"]: r["count"] for r in sent_rows},
            "avg_confidence": conf_row["avg_conf"] if conf_row and conf_row["avg_conf"] else 0,
            "min_confidence": conf_row["min_conf"] if conf_row and conf_row["min_conf"] else 0,
            "max_confidence": conf_row["max_conf"] if conf_row and conf_row["max_conf"] else 0,
        }


def render_stats(stats):
    """Render classification statistics."""
    st.header("📊 Classification Overview")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Feedback", stats["total_feedback"])
    with col2:
        st.metric("✅ Classified", stats["classified"])
    with col3:
        st.metric("⏳ Unclassified", stats["unclassified"])
    with col4:
        st.metric("⚠️ Needs Review", stats["needs_review"])

    if stats["classified"] > 0:
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Category Distribution")
            if stats["category_distribution"]:
                import pandas as pd
                df = pd.DataFrame(list(stats["category_distribution"].items()), columns=["Category", "Count"])
                st.bar_chart(df.set_index("Category"))
        with col2:
            st.subheader("Sentiment Distribution")
            if stats["sentiment_distribution"]:
                import pandas as pd
                df = pd.DataFrame(list(stats["sentiment_distribution"].items()), columns=["Sentiment", "Count"])
                st.bar_chart(df.set_index("Sentiment"))
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Avg Confidence", f"{stats['avg_confidence']:.2%}")
        with col2:
            st.metric("Min Confidence", f"{stats['min_confidence']:.2%}")
        with col3:
            st.metric("Max Confidence", f"{stats['max_confidence']:.2%}")


def run_classification(product_id: int, vibe, batch_size: int, max_retries: int, timeout: float, temperature: float, parallel_workers: int = 4, progress_callback=None):
    """Run batched classification on all unclassified feedback (10x+ faster)."""
    # Get unclassified feedback
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT f.feedback_id, f.feedback_text
            FROM feedback f
            WHERE f.product_id = ?
              AND NOT EXISTS (
                  SELECT 1 FROM classifications c
                  WHERE c.feedback_id = f.feedback_id
                    AND c.classification_status = 'active'
                    AND c.product_id = f.product_id
              )
        """, (product_id,)).fetchall()
    
    if not rows:
        return {"processed": 0, "success": 0, "failed": 0, "flagged": 0, "errors": []}
    
    # Initialize LLM provider
    provider = create_provider(vibe.provider)
    
    # Get classification repo for persistence
    class_repo = ClassificationRepository()
    
    # Prepare feedback items as (feedback_id, feedback_text) tuples
    feedback_items = [(row["feedback_id"], row["feedback_text"]) for row in rows]
    
    # Progress callback wrapper for batched processing
    total = len(feedback_items)
    processed_count = 0
    
    def batch_progress_callback(batch_progress: float, message: str):
        nonlocal processed_count
        if progress_callback:
            # Map batch progress to overall progress
            overall_progress = min(1.0, processed_count / total + (1 / len(feedback_items)) * batch_progress)
            progress_callback(overall_progress, message)
    
    # Run batched classification
    from productsignal.classification.service import classify_feedback_batch
    
    result = classify_feedback_batch(
        feedback_items=feedback_items,
        product_id=product_id,
        vibe=vibe,
        provider=provider,
        timeout_seconds=timeout,
        temperature=temperature,
        max_batch_size=batch_size,
        parallel_workers=parallel_workers,
    )
    
    # Persist results in bulk
    success = 0
    flagged = 0
    errors = []
    
    for batch_result in result.results:
        from productsignal.models.classification import ClassificationCreate
        create = ClassificationCreate(
            feedback_id=batch_result.classification.feedback_id,
            product_id=batch_result.classification.product_id,
            primary_category=batch_result.classification.primary_category,
            secondary_category=batch_result.classification.secondary_category,
            inferred_product_area=batch_result.classification.inferred_product_area,
            sentiment=batch_result.classification.sentiment,
            severity=batch_result.classification.severity,
            customer_intent=batch_result.classification.customer_intent,
            summary=batch_result.classification.summary,
            confidence=batch_result.classification.confidence,
            needs_review=batch_result.classification.needs_review,
            evidence_quotes=batch_result.classification.evidence_quotes,
            classification_reasoning=batch_result.classification.classification_reasoning,
            mentioned_feature=batch_result.classification.mentioned_feature,
            is_actionable=batch_result.classification.is_actionable,
            classification_status=batch_result.classification.classification_status,
            model_version=batch_result.classification.model_version,
            model_name=batch_result.classification.model_name,
            prompt_version=batch_result.classification.prompt_version,
            error_note=batch_result.classification.error_note,
        )
        class_repo.insert_classification(create)
        success += 1
        if batch_result.classification.needs_review:
            flagged += 1
    
    # Add errors
    errors = [{"feedback_id": fid, "error": err} for fid, err in result.errors]
    failed = result.failed
    
    # Progress callback for completion
    if progress_callback:
        progress_callback(1.0, f"Completed: {success} successful, {failed} failed")
    
    return {
        "processed": result.total_processed,
        "success": success,
        "failed": failed,
        "flagged": flagged,
        "errors": errors
    }


def render_classification_page():
    """Main classification page logic."""
    # Load vibe config
    try:
        vibe = load_vibe_config("saas")
    except Exception as e:
        st.error(f"Failed to load SaaS vibe config: {e}")
        return
    
    # Check LLM provider connection
    try:
        provider = create_provider(vibe.provider)
        # Quick health check using /models endpoint
        provider.health_check(timeout_seconds=5.0)
    except Exception as e:
        st.error(f"❌ Cannot connect to LLM provider ({vibe.provider.name}): {e}")
        st.info(f"Please ensure {vibe.provider.api_key_env} environment variable is set and valid.")
        return
    
    product_id = st.session_state.active_product.product_id
    
    # Render config
    render_classification_config(vibe)
    st.divider()
    
    # Render stats
    stats = get_classification_stats(product_id)
    render_stats(stats)
    st.divider()
    
    # Classification controls
    st.header("🚀 Run Classification")
    
    unclassified = stats["unclassified"]
    
    if unclassified == 0:
        st.success("✅ All feedback is already classified!")
        if st.button("🔄 Re-classify All (clears existing)", type="secondary"):
            # Clear existing classifications
            with get_connection() as conn:
                conn.execute("""
                    UPDATE classifications 
                    SET classification_status = 'superseded' 
                    WHERE product_id = ? AND classification_status = 'active'
                """, (product_id,))
                conn.commit()
            st.rerun()
        return
    
    st.info(f"📝 **{unclassified}** feedback records ready for classification")
    
    # Batch Recommendation Section
    st.subheader("📊 Batch Processing Recommendation")
    
    # Calculate optimal batch configuration
    batch_recommendation = vibe.provider.calculate_optimal_batch_config(unclassified)
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            "Recommended Batch Size", 
            batch_recommendation["recommended_batch_size"],
            help=f"Optimal items per API call (max: {vibe.provider.max_batch_size})"
        )
    with col2:
        st.metric(
            "Estimated Batches", 
            batch_recommendation["estimated_batches"],
            help="Number of API calls needed"
        )
    with col3:
        st.metric(
            "Estimated Time", 
            f"{batch_recommendation['estimated_time_minutes']:.1f} min",
            help="Estimated completion time with parallel processing"
        )
    with col4:
        st.metric(
            "Rate Limit (RPM)", 
            batch_recommendation["provider_rpm"],
            help=f"Provider limit: {batch_recommendation['provider_rpm']} RPM, using {batch_recommendation['effective_rpm']} RPM (safety: {batch_recommendation['safety_factor']:.0%})"
        )
    
    # Show recommendation details
    with st.expander("📋 Batch Processing Details", expanded=False):
        st.markdown(f"""
        **Provider:** {vibe.provider.name} ({vibe.provider.model})
        **Parallel Workers:** {batch_recommendation['parallel_workers']}
        **Safety Factor:** {batch_recommendation['safety_factor']:.0%}
        **Effective RPM:** {batch_recommendation['effective_rpm']} (from provider limit of {batch_recommendation['provider_rpm']})
        
        **How it works:**
        - Each batch processes up to {batch_recommendation['recommended_batch_size']} feedback items in a single API call
        - {batch_recommendation['estimated_batches']} batches will be created for {unclassified} items
        - Batches are processed in parallel with {batch_recommendation['parallel_workers']} workers
        - Rate limiting: {batch_recommendation['effective_rpm']} requests/minute (with {batch_recommendation['safety_factor']:.0%} safety margin)
        - Estimated completion: ~{batch_recommendation['estimated_time_minutes']:.1f} minutes
        
        **Benefits of batching:**
        - Reduces API calls by {batch_recommendation['recommended_batch_size']}x vs single-item processing
        - Significantly faster for large datasets
        - Better rate limit utilization
        """)
    
    # Configuration display
    st.subheader("⚙️ Classification Configuration")
    col1, col2, col3 = st.columns(3)
    with col1:
        # Use recommended batch size as default
        recommended_batch = batch_recommendation["recommended_batch_size"]
        batch_size = st.number_input(
            "Batch Size", 
            value=recommended_batch, 
            min_value=1, 
            max_value=vibe.provider.max_batch_size,
            help=f"Recommended: {recommended_batch} (max: {vibe.provider.max_batch_size})"
        )
    with col2:
        max_retries = st.number_input("Max Retries", value=vibe.classification.max_retries, min_value=0, max_value=10)
    with col3:
        timeout = st.number_input("Timeout (seconds)", value=float(vibe.classification.timeout_seconds), min_value=5.0, max_value=300.0, step=5.0)
    
    # Show parallel workers config
    col1, col2 = st.columns(2)
    with col1:
        parallel_workers = st.number_input(
            "Parallel Workers", 
            value=vibe.provider.parallel_workers, 
            min_value=1, 
            max_value=vibe.provider.parallel_workers,
            help=f"Number of concurrent batch workers (max: {vibe.provider.parallel_workers})"
        )
    with col2:
        temperature = st.slider("Temperature", 0.0, 1.0, vibe.classification.temperature, 0.05)
    
    # Run button
    if st.button("🚀 Start Classification", type="primary", use_container_width=True):
        run_classification_with_progress(product_id, vibe, batch_size, max_retries, timeout, temperature, parallel_workers)
    
    # Show previous results if available
    if "last_classification_result" in st.session_state:
        st.divider()
        st.subheader("Last Run Results")
        result = st.session_state.last_classification_result
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Processed", result["processed"])
        with col2:
            st.metric("✅ Success", result["success"])
        with col3:
            st.metric("❌ Failed", result["failed"])
        with col4:
            st.metric("⚠️ Flagged", result["flagged"])
        
        if result["errors"]:
            with st.expander(f"Errors ({len(result['errors'])})", expanded=False):
                for err in result["errors"][:20]:
                    st.error(f"Feedback {err['feedback_id']}: {err['error']}")
                if len(result["errors"]) > 20:
                    st.caption(f"... and {len(result['errors']) - 20} more errors")
        
        if st.button("🔄 Clear Results", use_container_width=True):
            del st.session_state.last_classification_result
            st.rerun()


def run_classification_with_progress(product_id: int, vibe, batch_size: int, max_retries: int, timeout: float, temperature: float, parallel_workers: int = 4):
    """Run classification with progress bar."""
    progress_bar = st.progress(0.0)
    status_text = st.empty()
    stats_placeholder = st.empty()
    
    def progress_callback(pct: float, msg: str):
        progress_bar.progress(pct)
        status_text.info(msg)
    
    try:
        with st.spinner("Initializing..."):
            result = run_classification(
                product_id=product_id,
                vibe=vibe,
                batch_size=batch_size,
                max_retries=max_retries,
                timeout=timeout,
                temperature=temperature,
                parallel_workers=parallel_workers,
                progress_callback=progress_callback
            )
        
        progress_bar.progress(1.0)
        status_text.success("✅ Classification complete!")
        
        # Store result
        st.session_state.last_classification_result = result
        
        # Show summary
        st.session_state.last_classification_result = result
        stats_placeholder.success(
            f"**Done!** Processed: {result['processed']} | "
            f"✅ Success: {result['success']} | "
            f"❌ Failed: {result['failed']} | "
            f"⚠️ Flagged: {result['flagged']}"
        )
        
        time.sleep(1)
        st.rerun()
        
    except Exception as e:
        progress_bar.empty()
        status_text.error(f"❌ Classification failed: {e}")


def main():
    """Main page entry point."""
    # Initialize session state
    if "db_initialized" not in st.session_state:
        st.session_state.db_initialized = False
    if "active_product" not in st.session_state:
        st.session_state.active_product = None

    # Initialize database
    if not st.session_state.db_initialized:
        try:
            from productsignal.db.connection import initialize_database
            initialize_database()
            st.session_state.db_initialized = True
        except Exception as e:
            st.error(f"❌ Database initialization failed: {e}")
            st.stop()

    render_sidebar()

    # Check active product
    if not check_active_product():
        return

    render_page_header()
    
    # Check Groq
    try:
        vibe = load_vibe_config("saas")
        provider = create_provider(vibe.provider)
        provider.health_check(timeout_seconds=5.0)
    except Exception as e:
        st.error(f"❌ Cannot connect to Groq: {e}")
        st.info("Please ensure GROQ_API_KEY environment variable is set and valid.")
        return

    render_classification_page()


if __name__ == "__main__":
    main()