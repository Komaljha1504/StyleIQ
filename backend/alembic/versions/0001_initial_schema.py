"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-11-29 17:47:35.531759
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
import pgvector.sqlalchemy
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('clothing_subcategories',
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('label', sa.String(length=80), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('slot', sa.String(length=20), nullable=False),
    sa.Column('tradition', sa.String(length=20), nullable=False),
    sa.Column('wearer', sa.String(length=20), nullable=False),
    sa.Column('default_formality', sa.SmallInteger(), nullable=False),
    sa.Column('default_warmth', sa.SmallInteger(), nullable=False),
    sa.Column('default_comfort', sa.SmallInteger(), nullable=False),
    sa.PrimaryKeyConstraint('code')
    )
    op.create_index(op.f('ix_clothing_subcategories_category'), 'clothing_subcategories', ['category'], unique=False)
    op.create_table('users',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('auth_provider', sa.String(length=20), nullable=False),
    sa.Column('external_id', sa.String(length=255), nullable=True),
    sa.Column('display_name', sa.String(length=80), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('auth_provider', 'external_id', name='uq_users_provider_external')
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('body_measurements',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('ciphertext', sa.LargeBinary(), nullable=False),
    sa.Column('consent_given_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('catalog_products',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('provider', sa.String(length=40), nullable=False),
    sa.Column('external_id', sa.String(length=120), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('brand', sa.String(length=80), nullable=False),
    sa.Column('subcategory', sa.String(length=40), nullable=False),
    sa.Column('color_name', sa.String(length=30), nullable=False),
    sa.Column('pattern', sa.String(length=30), nullable=False),
    sa.Column('styles', postgresql.ARRAY(sa.String(length=30)), nullable=False),
    sa.Column('wearer', sa.String(length=20), nullable=False),
    sa.Column('price', sa.Integer(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=True),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.Column('price_checked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['subcategory'], ['clothing_subcategories.code'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('provider', 'external_id', name='uq_catalog_provider_external')
    )
    op.create_index('ix_catalog_subcategory_price', 'catalog_products', ['subcategory', 'price'], unique=False)
    op.create_table('chat_sessions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('state', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chat_sessions_user_id'), 'chat_sessions', ['user_id'], unique=False)
    op.create_table('clothing_items',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=True),
    sa.Column('subcategory', sa.String(length=40), nullable=True),
    sa.Column('pattern', sa.String(length=30), nullable=True),
    sa.Column('formality', sa.SmallInteger(), nullable=True),
    sa.Column('warmth', sa.SmallInteger(), nullable=True),
    sa.Column('comfort', sa.SmallInteger(), nullable=True),
    sa.Column('fit', sa.String(length=20), nullable=True),
    sa.Column('styles', postgresql.ARRAY(sa.String(length=30)), nullable=False),
    sa.Column('occasions', postgresql.ARRAY(sa.String(length=40)), nullable=False),
    sa.Column('brand', sa.String(length=80), nullable=True),
    sa.Column('size', sa.String(length=20), nullable=True),
    sa.Column('purchase_price', sa.Integer(), nullable=True),
    sa.Column('purchase_date', sa.Date(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('favorite', sa.Boolean(), nullable=False),
    sa.Column('wear_count', sa.Integer(), nullable=False),
    sa.Column('last_worn_at', sa.Date(), nullable=True),
    sa.Column('analysis_source', sa.String(length=20), nullable=True),
    sa.Column('model_version', sa.String(length=80), nullable=True),
    sa.Column('processing_error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('processing','needs_review','ready','failed')", name='ck_item_status'),
    sa.CheckConstraint('comfort IS NULL OR comfort BETWEEN 1 AND 3', name='ck_item_comfort'),
    sa.CheckConstraint('formality IS NULL OR formality BETWEEN 1 AND 5', name='ck_item_formality'),
    sa.CheckConstraint('purchase_price IS NULL OR purchase_price >= 0', name='ck_item_price'),
    sa.CheckConstraint('warmth IS NULL OR warmth BETWEEN 0 AND 3', name='ck_item_warmth'),
    sa.ForeignKeyConstraint(['subcategory'], ['clothing_subcategories.code'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_items_user_category', 'clothing_items', ['user_id', 'category'], unique=False)
    op.create_index('ix_items_user_status', 'clothing_items', ['user_id', 'status'], unique=False)
    op.create_table('jobs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_jobs_status_created', 'jobs', ['status', 'created_at'], unique=False)
    op.create_table('llm_usage',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('input_tokens', sa.Integer(), nullable=False),
    sa.Column('output_tokens', sa.Integer(), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_llm_usage_user_id'), 'llm_usage', ['user_id'], unique=False)
    op.create_table('occasion_preferences',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=False),
    sa.Column('frequency', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'occasion')
    )
    op.create_table('optimization_runs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('budget', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('solver_status', sa.String(length=30), nullable=True),
    sa.Column('baseline_utility', sa.Float(), nullable=True),
    sa.Column('optimized_utility', sa.Float(), nullable=True),
    sa.Column('greedy_utility', sa.Float(), nullable=True),
    sa.Column('total_cost', sa.Integer(), nullable=True),
    sa.Column('candidates_considered', sa.Integer(), nullable=False),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('budget >= 0', name='ck_run_budget'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_optimization_runs_user_id'), 'optimization_runs', ['user_id'], unique=False)
    op.create_table('outfits',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('signature', sa.String(length=64), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=True),
    sa.Column('template', sa.String(length=30), nullable=True),
    sa.Column('score', sa.Float(), nullable=True),
    sa.Column('components', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('explanation', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'signature', name='uq_outfit_user_signature')
    )
    op.create_index(op.f('ix_outfits_user_id'), 'outfits', ['user_id'], unique=False)
    op.create_table('purchase_candidates',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('subcategory', sa.String(length=40), nullable=False),
    sa.Column('color_name', sa.String(length=30), nullable=False),
    sa.Column('pattern', sa.String(length=30), nullable=False),
    sa.Column('price', sa.Integer(), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['subcategory'], ['clothing_subcategories.code'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_purchase_candidates_user_id'), 'purchase_candidates', ['user_id'], unique=False)
    op.create_table('user_profiles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('gender', sa.String(length=30), nullable=True),
    sa.Column('wardrobe_preference', sa.String(length=20), nullable=False),
    sa.Column('lifestyle', sa.String(length=40), nullable=True),
    sa.Column('styles', postgresql.ARRAY(sa.String(length=30)), nullable=False),
    sa.Column('favorite_colors', postgresql.ARRAY(sa.String(length=30)), nullable=False),
    sa.Column('avoided_colors', postgresql.ARRAY(sa.String(length=30)), nullable=False),
    sa.Column('preferred_fits', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('sizes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('comfort_priority', sa.SmallInteger(), nullable=False),
    sa.Column('climate', sa.String(length=20), nullable=False),
    sa.Column('city', sa.String(length=80), nullable=True),
    sa.Column('latitude', sa.Double(), nullable=True),
    sa.Column('longitude', sa.Double(), nullable=True),
    sa.Column('monthly_budget', sa.Integer(), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('onboarding_step', sa.SmallInteger(), nullable=False),
    sa.Column('onboarding_completed', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('comfort_priority BETWEEN 1 AND 3', name='ck_profile_comfort'),
    sa.CheckConstraint('monthly_budget IS NULL OR monthly_budget >= 0', name='ck_profile_budget'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('wardrobe_insights',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('utility', sa.Float(), nullable=False),
    sa.Column('item_count', sa.Integer(), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_wardrobe_insights_user_id'), 'wardrobe_insights', ['user_id'], unique=False)
    op.create_table('attribute_corrections',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('attribute', sa.String(length=40), nullable=False),
    sa.Column('old_value', sa.String(length=120), nullable=True),
    sa.Column('new_value', sa.String(length=120), nullable=False),
    sa.Column('model_version', sa.String(length=80), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_attribute_corrections_item_id'), 'attribute_corrections', ['item_id'], unique=False)
    op.create_table('chat_messages',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('session_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('role', sa.String(length=12), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('mode', sa.String(length=20), nullable=True),
    sa.Column('tool_calls', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('cards', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_chat_messages_session_created', 'chat_messages', ['session_id', 'created_at'], unique=False)
    op.create_table('clothing_attributes',
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('attribute', sa.String(length=40), nullable=False),
    sa.Column('value', sa.String(length=120), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=True),
    sa.Column('source', sa.String(length=10), nullable=False),
    sa.Column('predicted_value', sa.String(length=120), nullable=True),
    sa.Column('alternatives', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('model_version', sa.String(length=80), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('item_id', 'attribute')
    )
    op.create_table('clothing_embeddings',
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('model_version', sa.String(length=80), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=768), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('item_id', 'model_version')
    )
    op.create_index(op.f('ix_clothing_embeddings_user_id'), 'clothing_embeddings', ['user_id'], unique=False)
    op.create_table('clothing_images',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('storage_key', sa.String(length=400), nullable=False),
    sa.Column('content_type', sa.String(length=40), nullable=False),
    sa.Column('width', sa.Integer(), nullable=False),
    sa.Column('height', sa.Integer(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('phash', sa.BigInteger(), nullable=True),
    sa.Column('mean_lab', postgresql.ARRAY(sa.Float()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('storage_key')
    )
    op.create_index(op.f('ix_clothing_images_item_id'), 'clothing_images', ['item_id'], unique=False)
    op.create_index(op.f('ix_clothing_images_user_id'), 'clothing_images', ['user_id'], unique=False)
    op.create_table('clothing_item_colors',
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('rank', sa.SmallInteger(), nullable=False),
    sa.Column('name', sa.String(length=30), nullable=False),
    sa.Column('hex', sa.String(length=7), nullable=False),
    sa.Column('lab_l', sa.Float(), nullable=False),
    sa.Column('lab_a', sa.Float(), nullable=False),
    sa.Column('lab_b', sa.Float(), nullable=False),
    sa.Column('ratio', sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('item_id', 'rank')
    )
    op.create_index(op.f('ix_clothing_item_colors_name'), 'clothing_item_colors', ['name'], unique=False)
    op.create_table('outfit_history',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('outfit_id', sa.UUID(), nullable=False),
    sa.Column('worn_on', sa.Date(), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['outfit_id'], ['outfits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'outfit_id', 'worn_on', name='uq_history_once_per_day')
    )
    op.create_index('ix_history_user_date', 'outfit_history', ['user_id', 'worn_on'], unique=False)
    op.create_table('outfit_items',
    sa.Column('outfit_id', sa.UUID(), nullable=False),
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('slot', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['clothing_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['outfit_id'], ['outfits.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('outfit_id', 'item_id')
    )
    op.create_index(op.f('ix_outfit_items_item_id'), 'outfit_items', ['item_id'], unique=False)
    op.create_table('purchase_recommendations',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('run_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('source_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('subcategory', sa.String(length=40), nullable=False),
    sa.Column('color_name', sa.String(length=30), nullable=False),
    sa.Column('price', sa.Integer(), nullable=False),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=True),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('explanation', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['run_id'], ['optimization_runs.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_purchase_recommendations_run_id'), 'purchase_recommendations', ['run_id'], unique=False)
    op.create_table('recommendation_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('outfit_id', sa.UUID(), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=True),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('score', sa.Float(), nullable=False),
    sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['outfit_id'], ['outfits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_rec_events_user_created', 'recommendation_events', ['user_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_recommendation_events_request_id'), 'recommendation_events', ['request_id'], unique=False)
    op.create_table('saved_outfits',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('outfit_id', sa.UUID(), nullable=False),
    sa.Column('note', sa.String(length=280), nullable=True),
    sa.Column('saved_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['outfit_id'], ['outfits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'outfit_id')
    )
    op.create_table('user_feedback',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('outfit_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('reasons', postgresql.ARRAY(sa.String(length=40)), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=True),
    sa.Column('components', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('like','dislike')", name='ck_feedback_kind'),
    sa.ForeignKeyConstraint(['outfit_id'], ['outfits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'outfit_id', name='uq_feedback_user_outfit')
    )
    op.create_index(op.f('ix_user_feedback_user_id'), 'user_feedback', ['user_id'], unique=False)
    op.create_table('wardrobe_gaps',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('insight_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('gap_type', sa.String(length=40), nullable=False),
    sa.Column('severity', sa.String(length=10), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('occasion', sa.String(length=40), nullable=True),
    sa.Column('suggested_subcategory', sa.String(length=40), nullable=True),
    sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['insight_id'], ['wardrobe_insights.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_wardrobe_gaps_insight_id'), 'wardrobe_gaps', ['insight_id'], unique=False)
    # ### end Alembic commands ###


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index(op.f('ix_wardrobe_gaps_insight_id'), table_name='wardrobe_gaps')
    op.drop_table('wardrobe_gaps')
    op.drop_index(op.f('ix_user_feedback_user_id'), table_name='user_feedback')
    op.drop_table('user_feedback')
    op.drop_table('saved_outfits')
    op.drop_index(op.f('ix_recommendation_events_request_id'), table_name='recommendation_events')
    op.drop_index('ix_rec_events_user_created', table_name='recommendation_events')
    op.drop_table('recommendation_events')
    op.drop_index(op.f('ix_purchase_recommendations_run_id'), table_name='purchase_recommendations')
    op.drop_table('purchase_recommendations')
    op.drop_index(op.f('ix_outfit_items_item_id'), table_name='outfit_items')
    op.drop_table('outfit_items')
    op.drop_index('ix_history_user_date', table_name='outfit_history')
    op.drop_table('outfit_history')
    op.drop_index(op.f('ix_clothing_item_colors_name'), table_name='clothing_item_colors')
    op.drop_table('clothing_item_colors')
    op.drop_index(op.f('ix_clothing_images_user_id'), table_name='clothing_images')
    op.drop_index(op.f('ix_clothing_images_item_id'), table_name='clothing_images')
    op.drop_table('clothing_images')
    op.drop_index(op.f('ix_clothing_embeddings_user_id'), table_name='clothing_embeddings')
    op.drop_table('clothing_embeddings')
    op.drop_table('clothing_attributes')
    op.drop_index('ix_chat_messages_session_created', table_name='chat_messages')
    op.drop_table('chat_messages')
    op.drop_index(op.f('ix_attribute_corrections_item_id'), table_name='attribute_corrections')
    op.drop_table('attribute_corrections')
    op.drop_index(op.f('ix_wardrobe_insights_user_id'), table_name='wardrobe_insights')
    op.drop_table('wardrobe_insights')
    op.drop_table('user_profiles')
    op.drop_index(op.f('ix_purchase_candidates_user_id'), table_name='purchase_candidates')
    op.drop_table('purchase_candidates')
    op.drop_index(op.f('ix_outfits_user_id'), table_name='outfits')
    op.drop_table('outfits')
    op.drop_index(op.f('ix_optimization_runs_user_id'), table_name='optimization_runs')
    op.drop_table('optimization_runs')
    op.drop_table('occasion_preferences')
    op.drop_index(op.f('ix_llm_usage_user_id'), table_name='llm_usage')
    op.drop_table('llm_usage')
    op.drop_index('ix_jobs_status_created', table_name='jobs')
    op.drop_table('jobs')
    op.drop_index('ix_items_user_status', table_name='clothing_items')
    op.drop_index('ix_items_user_category', table_name='clothing_items')
    op.drop_table('clothing_items')
    op.drop_index(op.f('ix_chat_sessions_user_id'), table_name='chat_sessions')
    op.drop_table('chat_sessions')
    op.drop_index('ix_catalog_subcategory_price', table_name='catalog_products')
    op.drop_table('catalog_products')
    op.drop_table('body_measurements')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_index(op.f('ix_clothing_subcategories_category'), table_name='clothing_subcategories')
    op.drop_table('clothing_subcategories')
    # ### end Alembic commands ###
