export type ProviderId = 'gemini' | 'ollama' | 'offline_template';
export type TextSafeZone = 'top' | 'center' | 'bottom';
export type TransitionType = 'cut' | 'fade' | 'zoom_in';
export type JobStatus = 'queued' | 'preparing' | 'rendering' | 'validating' | 'completed' | 'failed';

export type ClipAnalysisStatus =
  | 'CACHE HIT'
  | 'ANALYZED'
  | 'ANALYZING'
  | 'ANALYSIS FAILED'
  | 'NEEDS ANALYSIS'
  | 'MANUALLY TAGGED';

export interface ClipManifest {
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

export interface HealthResponse {
  status: string;
  active_provider: ProviderId;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  drawtext_available: boolean;
  font_resolved: boolean;
  rendering_available: boolean;
  warnings: string[];
  cache_dir_ready: boolean;
  providers: Record<ProviderId, ProviderHealthEntry>;
  stats: UsageAndCacheStats;
}

export interface SettingsResponse {
  active_provider: ProviderId;
  gemini_configured: boolean;
  gemini_model: string;
  ollama_base_url: string;
  ollama_vision_model: string;
  ollama_text_model: string;
  output_width: number;
  output_height: number;
  output_fps: number;
  max_upload_size_mb: number;
  cache_schema_version: number;
  analysis_version: number;
  available_vibes: string[];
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
