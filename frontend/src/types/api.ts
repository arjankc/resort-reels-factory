export type ActiveProviderId = 'gemini' | 'ollama' | 'offline_template';
export type ProviderId = ActiveProviderId;
export type TextSafeZone = 'top' | 'center' | 'bottom';
export type TransitionType = 'cut' | 'fade' | 'zoom_in' | 'slide' | 'wipe';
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

export interface ClipItem {
  manifest: ClipManifest;
  cache_hit?: boolean;
  asset_url: string;
  thumbnail_url: string | null;
  warnings?: string[];
  ui_status?: ClipAnalysisStatus;
  error_message?: string;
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
  overlay_text: string;
  text_position: TextSafeZone;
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
  audio_hash: string;
  is_saved_template: boolean;
  notes: string[];
  schema_version: number;
  provider: ProviderId;
  model: string | null;
  created_at: string;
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
