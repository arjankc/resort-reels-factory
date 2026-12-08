export type ActiveProviderId = 'gemini' | 'ollama' | 'offline_template';
export type ProviderId = ActiveProviderId;
export type TextSafeZone = 'top' | 'center' | 'bottom';
export type TransitionType =
  | 'cut'
  | 'fade'
  | 'fadeblack'
  | 'zoom_in'
  | 'zoom_out'
  | 'slide'
  | 'wipe'
  | 'circleopen';
export type SegmentVfx = 'none' | 'flash' | 'warm_grade';
export type JobStatus = 'queued' | 'preparing' | 'rendering' | 'validating' | 'completed' | 'failed';

export type ClipAnalysisStatus =
  | 'CACHE HIT'
  | 'ANALYZED'
  | 'ANALYZING'
  | 'ANALYSIS FAILED'
  | 'NEEDS ANALYSIS'
  | 'MANUALLY TAGGED';

export interface ClipManifest {
  media_type?: "video" | "image";
  clip_hash: string;
  filename: string;
  duration_sec: number;
  scene_tag: string;
  mood: string;
  camera_motion: string;
  hook_score: number;
  best_segment_start: number;
  best_segment_end: number;
  text_safe_zone: TextSafeZone;
  visual_summary: string;
  analyzed: boolean;
  manually_tagged: boolean;
  width: number | null;
  height: number | null;
  fps: number | null;
  schema_version: number;
  analysis_version: number;
  provider: ProviderId;
  model: string | null;
  created_at: string;
}

export interface MediaUsageEntry {
  times_planned: number;
  times_rendered: number;
  last_used_at: string | null;
  last_edl_id: string | null;
}

export type AiActivityKind = 'clip_analysis' | 'edl_generation' | 'file_upload' | 'other';
export type AiActivityStatus = 'running' | 'completed' | 'failed';

export interface AiCallSummary {
  provider: ProviderId;
  model: string | null;
  kind: AiActivityKind;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  duration_ms: number | null;
  message: string;
}

export interface AiActivitySnapshot {
  operation_id: string;
  kind: AiActivityKind;
  status: AiActivityStatus;
  provider: ProviderId;
  model: string | null;
  phase: string;
  message: string;
  progress_pct: number;
  asset_label: string | null;
  asset_hashes: string[];
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  duration_ms: number | null;
  error: string | null;
  started_at: string;
  updated_at: string;
}

export interface AiActivityFeed {
  current: AiActivitySnapshot | null;
  recent: AiActivitySnapshot[];
}

export interface GenerateEDLResponse {
  edl: EditDecisionList;
  ai_summary: AiCallSummary | null;
  selected_clip_hashes?: string[];
}

export interface ClipItem {
  manifest: ClipManifest;
  cache_hit?: boolean;
  asset_url: string;
  thumbnail_url: string | null;
  warnings?: string[];
  ui_status?: ClipAnalysisStatus;
  error_message?: string;
  usage?: MediaUsageEntry;
  ai_summary?: AiCallSummary | null;
}

export interface AudioBeatMap {
  audio_hash: string;
  filename: string;
  duration_sec: number;
  bpm: number | null;
  mood: string;
  beat_timestamps: number[];
  cut_timestamps: number[];
  drop_timestamp: number | null;
  energy_profile: string;
  warnings: string[];
  schema_version: number;
  analysis_version: number;
  provider: ProviderId;
  model: string | null;
  created_at: string;
}

export interface AudioUploadResponse {
  beat_map: AudioBeatMap;
  cache_hit: boolean;
  asset_url: string;
  warnings: string[];
}

export interface EDLSegment {
  segment_id: string;
  clip_hash: string;
  trim_start: number;
  trim_end: number;
  transition: TransitionType;
  vfx?: SegmentVfx;
  overlay_text: string;
  text_position: TextSafeZone;
}

export interface KaraokeWord {
  start: number;
  end: number;
  text: string;
}

export interface EditDecisionList {
  edl_id: string;
  template_name: string;
  target_vibe: string;
  target_duration_sec: number;
  total_duration_sec: number;
  hook_caption: string;
  social_post_caption: string;
  hashtags: string[];
  segments: EDLSegment[];
  karaoke_enabled?: boolean;
  karaoke_words?: KaraokeWord[];
  audio_hash: string;
  audio_start_sec?: number;
  is_saved_template: boolean;
  notes: string[];
  reference_profile_id?: string | null;
  reference_project_id?: string | null;
  schema_version: number;
  provider: ProviderId;
  model: string | null;
  created_at: string;
}

export interface HyperframesExportResponse {
  edl_id: string;
  project_url: string;
  entry: string;
  duration_sec: number;
  segment_count: number;
  message: string;
}

export interface UsageAndCacheStats {
  cached_clips: number;
  cached_audio: number;
  saved_templates: number;
  rendered_outputs: number;
  cache_hits: number;
  cache_misses: number;
  gemini_model_requests: number;
  gemini_file_uploads: number;
  ollama_requests: number;
  videos_rendered: number;
}

export interface ProviderHealthEntry {
  available: boolean;
  configured: boolean;
  message: string;
  models: string[];
  details?: Record<string, unknown>;
}

export interface DailyGeminiUsageSummary {
  local_date: string;
  request_count: number;
  success_count: number;
  failure_count: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  tokens_available_requests: number;
  estimated_cost_usd: number | null;
  estimation_status: 'accurate' | 'partial' | 'pricing_unconfigured' | 'tokens_unavailable' | 'no_requests';
  estimation_note: string;
  warning_active: boolean;
  stop_reached: boolean;
}

export interface GeminiUsageRecord {
  request_id: string;
  timestamp_utc: string;
  local_date: string;
  timezone: string;
  model: string;
  request_type: 'clip_analysis' | 'edl_generation' | 'file_upload' | 'other';
  asset_hashes: string[];
  success: boolean;
  error_message: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  usage_metadata: Record<string, number | string | boolean | null>;
  estimated_cost_usd: number | null;
}

export interface GeminiUsageReport {
  timezone: string;
  current_local_date: string;
  budget: {
    daily_budget_usd: number;
    warning_threshold_usd: number;
    stop_threshold_usd: number;
    input_cost_per_1m_usd: number | null;
    output_cost_per_1m_usd: number | null;
    pricing_configured: boolean;
  };
  today: DailyGeminiUsageSummary;
  history: DailyGeminiUsageSummary[];
  recent_requests: GeminiUsageRecord[];
  disclaimer: string;
}

export interface HealthResponse {
  status: string;
  active_provider: ProviderId;
  active_providers?: ActiveProviderId[];
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  drawtext_available: boolean;
  font_resolved: boolean;
  rendering_available: boolean;
  warnings: string[];
  cache_dir_ready: boolean;
  providers: Record<ProviderId, ProviderHealthEntry>;
  stats: UsageAndCacheStats;
  gemini_usage_today?: DailyGeminiUsageSummary;
}

export interface BrandSummary {
  slug: string;
  resort_name: string;
  brand_line?: string;
  positioning?: string;
  campaigns: string[];
}

export interface SettingsResponse {
  active_provider: ProviderId;
  active_providers?: ActiveProviderId[];
  gemini_configured: boolean;
  gemini_model: string;
  gemini_daily_budget_usd?: number;
  gemini_budget_warning_usd?: number;
  gemini_budget_stop_usd?: number;
  gemini_pricing_configured?: boolean;
  app_timezone?: string;
  output_width: number;
  output_height: number;
  output_fps: number;
  max_upload_size_mb: number;
  cache_schema_version: number;
  analysis_version: number;
  available_vibes: string[];
  available_brands?: BrandSummary[];
}

export interface RenderJobRecord {
  job_id: string;
  edl_id: string;
  status: JobStatus;
  progress_pct: number;
  message: string;
  error: string | null;
  output_filename: string | null;
  output_url: string | null;
  duration_sec: number | null;
  file_size_bytes: number | null;
  reference_profile_id?: string | null;
  reference_project_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface LibraryResponse {
  clips: ClipItem[];
  audio_tracks: Array<{ beat_map: AudioBeatMap; asset_url: string }>;
  templates: EditDecisionList[];
  outputs: Array<{ edl_id: string; filename: string; url: string; size_bytes: number }>;
  jobs: RenderJobRecord[];
  stats: UsageAndCacheStats;
}

export interface ManualTagPayload {
  scene_tag: string;
  mood: string;
  camera_motion: string;
  hook_score: number;
  best_segment_start: number;
  best_segment_end: number;
  text_safe_zone: TextSafeZone;
  visual_summary: string;
}

// ---------------------------------------------------------------------------
// Local media library (Phase 11)
// ---------------------------------------------------------------------------

export type MediaKind = 'video' | 'audio' | 'image';
export type MediaSourceType = 'videos' | 'audio' | 'images' | 'mixed';
export type LibraryAnalysisStatus =
  | 'not_analyzed'
  | 'cached'
  | 'analyzing'
  | 'analyzed'
  | 'failed'
  | 'manually_tagged'
  | 'unavailable';
export type ScanJobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export const EDITORIAL_TAGS = [
  'day_visit',
  'coffee',
  'dining',
  'food',
  'nature',
  'mountain_view',
  'accommodation',
  'glamping',
  'room_view',
  'relaxation',
  'social_gathering',
  'hospitality',
  'event',
  'breakfast',
  'sunset',
  'architecture',
  'outdoor_experience',
] as const;

export type EditorialTag = (typeof EDITORIAL_TAGS)[number];

export interface MediaAssetLocation {
  source_id: string;
  path: string;
  file_size_bytes: number;
  modified_at: string | null;
}

export interface MediaSource {
  source_id: string;
  name: string;
  root_path: string;
  source_type: MediaSourceType;
  enabled: boolean;
  created_at: string;
  last_scanned_at: string | null;
  last_scan_status: string | null;
  asset_count: number;
  scan_errors: string[];
}

export interface MediaAsset {
  asset_id: string;
  media_type: MediaKind;
  filename: string;
  relative_path: string;
  source_id: string;
  sha256: string;
  file_size_bytes: number;
  created_at: string;
  modified_at: string | null;
  indexed_at: string;
  available: boolean;
  thumbnail_path: string | null;
  analysis_status: LibraryAnalysisStatus;
  user_tags: string[];
  notes: string;
  is_favorite: boolean;
  locations: MediaAssetLocation[];
  duration_sec: number | null;
  width: number | null;
  height: number | null;
  aspect_ratio: number | null;
  fps: number | null;
  video_codec: string | null;
  audio_present: boolean | null;
  image_format: string | null;
  sample_rate: number | null;
  channels: number | null;
  audio_codec: string | null;
  bpm: number | null;
  mood: string | null;
}

export interface MediaAssetListItem extends MediaAsset {
  thumbnail_url: string;
  preview_url: string;
  clip_manifest: ClipManifest | null;
}

export interface MediaAssetListResponse {
  total: number;
  offset: number;
  limit: number;
  items: MediaAssetListItem[];
}

export interface MediaAssetListFilters {
  media_type?: MediaKind;
  source_id?: string;
  scene_tag?: string;
  editorial_tag?: string;
  analysis_status?: LibraryAnalysisStatus;
  favorite?: boolean;
  q?: string;
  available?: boolean;
  offset?: number;
  limit?: number;
  sort?: string;
}

export interface MediaSourceCreateRequest {
  name: string;
  root_path: string;
  source_type?: MediaSourceType;
  enabled?: boolean;
}

export interface MediaSourceUpdateRequest {
  name?: string;
  enabled?: boolean;
}

export interface MediaAssetUpdateRequest {
  user_tags?: string[];
  notes?: string;
  is_favorite?: boolean;
}

export interface BatchTagsRequest {
  asset_ids: string[];
  add_tags?: string[];
  remove_tags?: string[];
  is_favorite?: boolean;
  notes?: string;
}

export interface LibraryScanJob {
  job_id: string;
  source_id: string | null;
  status: ScanJobStatus;
  full_verify: boolean;
  total_candidates: number;
  processed: number;
  succeeded: number;
  failed: number;
  current_filename: string | null;
  progress_pct: number;
  error_summary: string[];
  message: string;
  created_at: string;
  updated_at: string;
}

export interface MediaCollection {
  collection_id: string;
  name: string;
  asset_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface MediaCollectionCreateRequest {
  name: string;
  asset_ids?: string[];
}

export interface MediaCollectionUpdateRequest {
  name?: string;
  add_asset_ids?: string[];
  remove_asset_ids?: string[];
}

export interface LibraryStats {
  total_videos: number;
  total_audio: number;
  total_images: number;
  analyzed_assets: number;
  unanalyzed_assets: number;
  unavailable_assets: number;
  favorites: number;
  source_count: number;
  indexed_bytes: number;
  active_scan_jobs: number;
  editorial_tags: string[];
}

export type AddToStudioResponse =
  | { kind: 'clip'; item: ClipItem }
  | { kind: 'audio'; beat_map: AudioBeatMap; asset_url: string };

export type AppView = 'studio' | 'media-library' | 'templates' | 'render-history' | 'settings' | 'reference-reels';


export interface ReferenceExtractedFrame {
  timestamp_sec: number;
  file_path: string;
}

export interface ReferenceSceneSegment {
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  representative_frame: string | null;
  detection_method: string;
  confidence: number | null;
}

export interface ReferenceAsset {
  reference_id: string;
  original_filename: string;
  stored_filename: string;
  file_hash: string;
  file_size: number;
  duration_seconds: number;
  width: number;
  height: number;
  frame_rate: number;
  aspect_ratio: number;
  video_codec: string;
  audio_codec: string | null;
  has_audio: boolean;
  import_timestamp: string;
  analysis_status: 'pending' | 'analyzing' | 'complete' | 'failed';
  thumbnail_path: string | null;
  extracted_frames: ReferenceExtractedFrame[];
  scene_timeline: ReferenceSceneSegment[];
  metadata_version: number;
}

export interface ProfileCreativeDirection {
  mood: string;
  energy: string;
  visual_style: string;
  story_structure: string;
  hook_type: string;
  ending_type: string;
}

export interface ProfileTechnical {
  duration_seconds: number;
  width: number;
  height: number;
  frame_rate: number;
}

export interface ProfilePacing {
  average_shot_duration: number;
  minimum_shot_duration: number;
  maximum_shot_duration: number;
  cut_density: string;
}

export interface ReferenceShotProfile {
  shot_index: number;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  shot_type: string;
  visual_description: string;
  editorial_role: string;
  transition_in: string;
  transition_out: string;
  estimated_motion?: string | null;
  text_overlay: boolean;
  confidence?: number | null;
}

export interface ReferenceStyleProfile {
  profile_id: string;
  reference_id: string;
  name: string;
  version: number;
  summary: string;
  creative_direction: ProfileCreativeDirection;
  technical: ProfileTechnical;
  pacing: ProfilePacing;
  shot_sequence: ReferenceShotProfile[];
  transitions: string[];
  typography: Record<string, any>;
  colour_profile: Record<string, any>;
  audio_profile: Record<string, any>;
  confidence: Record<string, any>;
  limitations: string[];
  created_at: string;
}

export interface ShotMatchScore {
  clip_hash: string;
  score: number;
  reasons: string[];
}

export interface ShotAssignment {
  shot_index: number;
  asset_hash: string | null;
  source_start_seconds: number | null;
  source_end_seconds: number | null;
  crop_mode: string;
  user_selected: boolean;
  recommendation_score: number | null;
  recommendation_reasons: string[];
  notes: string | null;
}

export interface ReferenceAssignmentProject {
  project_id: string;
  profile_id: string;
  name: string;
  assignments: ShotAssignment[];
  audio_hash: string | null;
  created_at?: string;
  updated_at?: string;
}


