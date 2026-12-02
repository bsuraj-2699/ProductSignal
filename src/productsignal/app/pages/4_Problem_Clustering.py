"""
Problem Clustering Page for ProductSignal.

Allows users to run clustering, view clusters, inspect evidence,
and manually correct cluster assignments.
"""

import streamlit as st
from pathlib import Path
import sys

# Add src to path for imports
src_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(src_path))

from productsignal.db.connection import check_database_health
from productsignal.clustering.service import ClusteringServiceImpl, ClusteringServiceError
from productsignal.clustering.models import (
    MergeClustersRequest, SplitClusterRequest, MoveFeedbackRequest
)
from productsignal.config import load_vibe_config
from productsignal._paths import get_supported_dataset_path


st.set_page_config(
    page_title="Problem Clustering - ProductSignal",
    page_icon="🔍",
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
    st.title("🔍 Problem Clustering")
    st.subheader("Discover recurring customer problems from feedback")

    st.markdown("""
    Group semantically similar feedback into problem clusters using AI-powered embeddings.
    Adjust sensitivity, inspect evidence, and manually correct assignments.
    """)


def render_clustering_config(vibe):
    """Render clustering configuration controls."""
    with st.expander("⚙️ Clustering Configuration", expanded=False):
        col1, col2, col3 = st.columns(3)

        with col1:
            similarity_threshold = st.slider(
                "Similarity Threshold",
                min_value=0.5,
                max_value=0.95,
                value=float(vibe.clustering.similarity_threshold),
                step=0.05,
                help="Minimum cosine similarity for feedback to be grouped together. Higher = tighter clusters."
            )

        with col2:
            min_cluster_size = st.number_input(
                "Min Cluster Size",
                min_value=1,
                max_value=20,
                value=int(vibe.clustering.min_cluster_size),
                help="Minimum number of feedback records to form a cluster."
            )

        with col3:
            max_clusters = st.number_input(
                "Max Clusters",
                min_value=5,
                max_value=200,
                value=int(vibe.clustering.max_clusters),
                help="Maximum number of clusters to create. Excess clusters will be merged."
            )

        representative_selection = st.selectbox(
            "Representative Selection",
            options=["centroid", "medoid"],
            index=0 if vibe.clustering.representative_selection == "centroid" else 1,
            help="How to select representative feedback for each cluster."
        )

        return {
            "similarity_threshold": similarity_threshold,
            "min_cluster_size": min_cluster_size,
            "max_clusters": max_clusters,
            "representative_selection": representative_selection,
        }


def render_run_clustering(service, config, product_id):
    """Render run clustering button and progress."""
    st.header("1️⃣ Run Clustering")

    col1, col2 = st.columns([3, 1])

    with col1:
        if st.button("🚀 Run Clustering", type="primary", use_container_width=True):
            run_clustering_with_progress(service, config, product_id)

    with col2:
        if st.button("🗑️ Clear Clusters", use_container_width=True):
            clear_clusters(service, product_id)

    # Progress placeholder
    progress_placeholder = st.empty()
    status_placeholder = st.empty()

    return progress_placeholder, status_placeholder


def run_clustering_with_progress(service, config, product_id):
    """Run clustering with progress updates."""
    progress_bar = st.progress(0.0)
    status_text = st.empty()

    def progress_callback(pct: float, msg: str):
        progress_bar.progress(pct)
        status_text.info(msg)

    try:
        with st.spinner("Running clustering pipeline..."):
            result = service.run_clustering(
                product_id=product_id,
                similarity_threshold=config["similarity_threshold"],
                min_cluster_size=config["min_cluster_size"],
                max_clusters=config["max_clusters"],
                representative_selection=config["representative_selection"],
                progress_callback=progress_callback,
            )

        progress_bar.progress(1.0)
        status_text.success("✅ Clustering complete!")

        # Show results
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Clusters Created", result.clusters_created)
        with col2:
            st.metric("Feedback Clustered", result.feedback_clustered)
        with col3:
            st.metric("Feedback Unclustered", result.feedback_unclustered)
        with col4:
            st.metric("Duration", f"{result.duration_seconds:.1f}s")

        if result.clusters_created == 0:
            st.warning("No clusters formed. Try lowering the similarity threshold.")

        st.rerun()

    except ClusteringServiceError as e:
        progress_bar.empty()
        status_text.error(f"❌ Clustering failed: {e}")
    except Exception as e:
        progress_bar.empty()
        status_text.error(f"❌ Unexpected error: {e}")


def clear_clusters(service, product_id):
    """Archive all active clusters for the product."""
    try:
        archived = service._cluster_repo.archive_active_clusters(product_id)
        st.success(f"Archived {archived} clusters")
        st.rerun()
    except Exception as e:
        st.error(f"Failed to clear clusters: {e}")


def render_cluster_list(service, product_id):
    """Render list of clusters."""
    st.header("2️⃣ Problem Clusters")

    clusters = service.get_clusters(product_id, status="active")

    if not clusters:
        st.info("No active clusters. Run clustering to discover problems.")
        return

    # Cluster selection for bulk actions
    selected_clusters = []

    for cluster in clusters:
        with st.container():
            col1, col2, col3, col4, col5, col6 = st.columns([0.5, 3, 1, 1, 1, 1])

            with col1:
                selected = st.checkbox("", key=f"select_{cluster.cluster_id}", label_visibility="collapsed")
                if selected:
                    selected_clusters.append(cluster.cluster_id)

            with col2:
                if st.button(cluster.problem_title, key=f"title_{cluster.cluster_id}", use_container_width=True):
                    st.session_state.selected_cluster_id = cluster.cluster_id
                    st.rerun()

            with col3:
                st.metric("Count", cluster.feedback_count)

            with col4:
                st.metric("Confidence", f"{cluster.cluster_confidence:.2f}")

            with col5:
                sources = cluster.source_distribution or {}
                st.caption(f"Sources: {sum(sources.values())}")

            with col6:
                st.caption(f"Status: {cluster.status}")

            st.divider()

    # Bulk actions
    if selected_clusters:
        st.subheader("Bulk Actions")
        col1, col2 = st.columns(2)
        with col1:
            if len(selected_clusters) == 2:
                if st.button("🔗 Merge Selected", type="primary", use_container_width=True):
                    st.session_state.merge_cluster_ids = selected_clusters
                    st.rerun()
            else:
                st.caption("Select exactly 2 clusters to merge")
        with col2:
            if st.button("🗑️ Archive Selected", use_container_width=True):
                archive_clusters(service, selected_clusters)


def archive_clusters(service, cluster_ids):
    """Archive selected clusters."""
    for cid in cluster_ids:
        service._cluster_repo.update_cluster(cid, type('obj', (object,), {'status': 'archived'})())
    st.success(f"Archived {len(cluster_ids)} clusters")
    st.rerun()


def render_cluster_detail(service, cluster_id):
    """Render cluster detail view with member feedback."""
    detail = service.get_cluster_detail(cluster_id)

    if not detail:
        st.error("Cluster not found")
        return

    st.header(f"📋 Cluster Detail: {detail.problem_title}")

    # Cluster metadata
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Feedback Count", detail.feedback_count)
    with col2:
        st.metric("Confidence", f"{detail.cluster_confidence:.2f}")
    with col3:
        st.metric("Status", detail.status)

    if detail.problem_description:
        st.markdown(f"**Description:** {detail.problem_description}")

    # Distributions
    col1, col2 = st.columns(2)
    with col1:
        if detail.source_distribution:
            st.subheader("Source Distribution")
            for src, count in detail.source_distribution.items():
                st.caption(f"• {src}: {count}")
    with col2:
        if detail.segment_distribution:
            st.subheader("Segment Distribution")
            for seg, count in detail.segment_distribution.items():
                st.caption(f"• {seg}: {count}")

    if detail.first_observed_at and detail.last_observed_at:
        st.caption(f"First seen: {detail.first_observed_at[:10]} | Last seen: {detail.last_observed_at[:10]}")

    if detail.related_product_areas:
        st.caption(f"Product Areas: {', '.join(detail.related_product_areas)}")

    st.divider()

    # Member feedback
    st.subheader("Member Feedback")

    if not detail.members:
        st.info("No member feedback found")
        return

    # Feedback selection for split/move
    selected_feedback = []

    for i, member in enumerate(detail.members):
        with st.container():
            col1, col2, col3, col4 = st.columns([0.5, 0.5, 4, 1])

            with col1:
                selected = st.checkbox("", key=f"fb_select_{member.feedback_id}", label_visibility="collapsed")
                if selected:
                    selected_feedback.append(member.feedback_id)

            with col2:
                if member.is_representative:
                    st.markdown("⭐ **Rep**")
                else:
                    st.write("")

            with col3:
                # Feedback text with metadata
                text_preview = member.feedback_text[:300] + ("..." if len(member.feedback_text) > 300 else "")
                st.markdown(f"**{text_preview}**")
                meta_parts = []
                if member.source:
                    meta_parts.append(f"Source: {member.source}")
                if member.customer_segment:
                    meta_parts.append(f"Segment: {member.customer_segment}")
                if member.created_at:
                    meta_parts.append(f"Date: {member.created_at[:10]}")
                st.caption(" | ".join(meta_parts))

            with col4:
                st.caption(f"Sim: {member.similarity_score:.2f}")

            st.divider()

    # Actions for selected feedback
    if selected_feedback:
        st.subheader("Feedback Actions")
        col1, col2 = st.columns(2)

        with col1:
            if st.button("✂️ Split Selection", type="primary", use_container_width=True):
                st.session_state.split_feedback_ids = selected_feedback
                st.session_state.split_from_cluster = cluster_id
                st.rerun()

        with col2:
            if st.button("➡️ Move to Cluster", use_container_width=True):
                st.session_state.move_feedback_ids = selected_feedback
                st.session_state.move_from_cluster = cluster_id
                st.rerun()


def render_merge_modal(service):
    """Render merge clusters modal."""
    if "merge_cluster_ids" not in st.session_state:
        return

    cluster_ids = st.session_state.merge_cluster_ids
    clusters = [service.get_cluster_detail(cid) for cid in cluster_ids]
    clusters = [c for c in clusters if c]

    if len(clusters) != 2:
        st.error("Invalid merge selection")
        del st.session_state.merge_cluster_ids
        return

    with st.form("merge_form"):
        st.subheader("🔗 Merge Clusters")
        st.write(f"Merging **{clusters[0].problem_title}** ({clusters[0].feedback_count} feedback) into **{clusters[1].problem_title}** ({clusters[1].feedback_count} feedback)")

        target = st.radio(
            "Target cluster (will keep this title):",
            options=[c.cluster_id for c in clusters],
            format_func=lambda x: next(c.problem_title for c in clusters if c.cluster_id == x)
        )

        submitted = st.form_submit_button("Merge", type="primary")

        if submitted:
            source = next(cid for cid in cluster_ids if cid != target)
            try:
                service.merge_clusters(MergeClustersRequest(
                    source_cluster_id=source,
                    target_cluster_id=target
                ))
                st.success("Clusters merged successfully!")
                del st.session_state.merge_cluster_ids
                st.rerun()
            except Exception as e:
                st.error(f"Merge failed: {e}")


def render_split_modal(service):
    """Render split cluster modal."""
    if "split_feedback_ids" not in st.session_state:
        return

    feedback_ids = st.session_state.split_feedback_ids
    cluster_id = st.session_state.split_from_cluster

    with st.form("split_form"):
        st.subheader("✂️ Split Cluster")
        st.write(f"Creating new cluster from {len(feedback_ids)} selected feedback records")

        new_title = st.text_input("New Cluster Title *", max_chars=80, placeholder="e.g., Mobile App Sync Crashes")
        new_description = st.text_area("New Cluster Description", max_chars=300, placeholder="Describe the problem...")

        submitted = st.form_submit_button("Split", type="primary")

        if submitted:
            if not new_title.strip():
                st.error("Title is required")
            else:
                try:
                    service.split_cluster(SplitClusterRequest(
                        cluster_id=cluster_id,
                        feedback_ids=feedback_ids,
                        new_title=new_title.strip(),
                        new_description=new_description.strip() if new_description else None
                    ))
                    st.success("Cluster split successfully!")
                    del st.session_state.split_feedback_ids
                    del st.session_state.split_from_cluster
                    st.rerun()
                except Exception as e:
                    st.error(f"Split failed: {e}")


def render_move_modal(service, product_id):
    """Render move feedback modal."""
    if "move_feedback_ids" not in st.session_state:
        return

    feedback_ids = st.session_state.move_feedback_ids
    from_cluster = st.session_state.move_from_cluster

    # Get available target clusters
    clusters = service.get_clusters(product_id, status="active")
    target_options = [c for c in clusters if c.cluster_id != from_cluster]

    if not target_options:
        st.error("No other clusters available to move to")
        del st.session_state.move_feedback_ids
        del st.session_state.move_from_cluster
        return

    with st.form("move_form"):
        st.subheader("➡️ Move Feedback")
        st.write(f"Moving {len(feedback_ids)} feedback record(s) from cluster {from_cluster}")

        target = st.selectbox(
            "Target Cluster *",
            options=[c.cluster_id for c in target_options],
            format_func=lambda x: next(c.problem_title for c in target_options if c.cluster_id == x)
        )

        submitted = st.form_submit_button("Move", type="primary")

        if submitted:
            try:
                for fid in feedback_ids:
                    service.move_feedback(MoveFeedbackRequest(
                        feedback_id=fid,
                        from_cluster_id=from_cluster,
                        to_cluster_id=target
                    ))
                st.success("Feedback moved successfully!")
                del st.session_state.move_feedback_ids
                del st.session_state.move_from_cluster
                st.rerun()
            except Exception as e:
                st.error(f"Move failed: {e}")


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

    # Load vibe config for defaults
    try:
        vibe = load_vibe_config("saas")
    except Exception as e:
        st.error(f"Failed to load SaaS vibe config: {e}")
        st.stop()

    # Initialize clustering service
    product_id = st.session_state.active_product.product_id
    service = ClusteringServiceImpl()

    # Render clustering config
    config = render_clustering_config(vibe)

    st.divider()

    # Render run clustering
    render_run_clustering(service, config, product_id)

    st.divider()

    # Render modals first (they handle form submissions)
    render_merge_modal(service)
    render_split_modal(service)
    render_move_modal(service, product_id)

    # Check if a cluster is selected for detail view
    if "selected_cluster_id" in st.session_state:
        render_cluster_detail(service, st.session_state.selected_cluster_id)
        if st.button("← Back to Cluster List"):
            del st.session_state.selected_cluster_id
            st.rerun()
    else:
        render_cluster_list(service, product_id)


if __name__ == "__main__":
    main()