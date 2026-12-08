import { useState, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Upload, Trash2, Video, X, Sparkles, Wand2 } from 'lucide-react';
import { api } from '../../api/client';
import type { ReferenceAsset, ReferenceStyleProfile } from '../../types/api';
import { ReferenceMatchingWorkspace } from './ReferenceMatchingWorkspace';

export function ReferenceReelsPage({ onEdlGenerated }: { onEdlGenerated?: (edl: import("../../types/api").EditDecisionList) => void }) {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedRef, setSelectedRef] = useState<ReferenceAsset | null>(null);
  const [activeTab, setActiveTab] = useState<'timeline' | 'analysis'>('timeline');
  const [matchingProfile, setMatchingProfile] = useState<ReferenceStyleProfile | null>(null);

  const { data: references = [], isLoading } = useQuery<ReferenceAsset[]>({
    queryKey: ['references'],
    queryFn: api.listReferences,
  });

  const { data: profiles = [] } = useQuery<ReferenceStyleProfile[]>({
    queryKey: ['referenceProfiles', selectedRef?.reference_id],
    queryFn: () => api.listReferenceProfiles(selectedRef!.reference_id),
    enabled: !!selectedRef,
  });

  const analyzeMutation = useMutation({
    mutationFn: async ({ refId }: { refId: string; provider?: string }) => 
      await api.analyzeReference(refId), // we could pass provider later if needed
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['referenceProfiles', selectedRef?.reference_id] });
      queryClient.invalidateQueries({ queryKey: ['references'] });
      setActiveTab('analysis');
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => await api.importReference(file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['references'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (refId: string) => await api.deleteReference(refId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['references'] });
      setSelectedRef(null);
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      uploadMutation.mutate(file);
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  return (
    <div className="flex h-full flex-col p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Reference Reels</h1>
        <div>
          <input
            type="file"
            accept="video/mp4,video/quicktime"
            className="hidden"
            ref={fileInputRef}
            onChange={handleFileChange}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadMutation.isPending}
            className="flex items-center gap-2 rounded bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {uploadMutation.isPending ? 'Importing...' : 'Import Reference'}
          </button>
        </div>
      </div>

      {isLoading ? (
        <p>Loading references...</p>
      ) : references.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed border-gray-300 py-12 text-gray-500">
          <Video className="mb-4 h-12 w-12 text-gray-400" />
          <p className="text-lg font-medium text-gray-900">No references yet</p>
          <p className="mt-1 text-sm text-gray-500">Import a video to use as a style reference.</p>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-6 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
          {references.map((ref) => (
            <div
              key={ref.reference_id}
              onClick={() => setSelectedRef(ref)}
              className="group cursor-pointer overflow-hidden rounded-lg border bg-white shadow-sm transition-all hover:border-indigo-500 hover:shadow-md"
            >
              <div className="relative aspect-[9/16] bg-gray-100">
                {ref.thumbnail_path ? (
                  <img
                    src={`/api/references/${ref.reference_id}/thumbnail`}
                    alt={ref.original_filename}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center">
                    <Video className="h-8 w-8 text-gray-300" />
                  </div>
                )}
                <div className="absolute inset-0 bg-black/40 opacity-0 transition-opacity group-hover:opacity-100 flex items-center justify-center">
                  <span className="text-white font-medium text-sm">View Details</span>
                </div>
              </div>
              <div className="p-3">
                <p className="truncate text-sm font-medium text-gray-900" title={ref.original_filename}>
                  {ref.original_filename}
                </p>
                <div className="mt-1 flex items-center justify-between text-xs text-gray-500">
                  <span>{ref.duration_seconds.toFixed(1)}s</span>
                  <span>{ref.scene_timeline.length} scenes</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {selectedRef && !matchingProfile && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 sm:p-6 lg:p-8">
          <div className="flex h-full w-full max-w-6xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b px-6 py-4">
              <h2 className="text-xl font-semibold text-gray-900 truncate pr-4">{selectedRef.original_filename}</h2>
              <div className="flex items-center gap-4">
                <button
                  onClick={() => {
                    if (confirm('Are you sure you want to delete this reference?')) {
                      deleteMutation.mutate(selectedRef.reference_id);
                    }
                  }}
                  className="flex items-center gap-2 text-sm font-medium text-red-600 hover:text-red-700"
                >
                  <Trash2 className="h-4 w-4" />
                  Delete
                </button>
                <button
                  onClick={() => setSelectedRef(null)}
                  className="rounded p-2 hover:bg-gray-100"
                >
                  <X className="h-5 w-5 text-gray-500" />
                </button>
              </div>
            </div>

            <div className="flex flex-1 overflow-hidden">
              <div className="w-1/3 border-r bg-gray-50 p-6 flex flex-col items-center">
                <video
                  src={`/api/references/${selectedRef.reference_id}/video`}
                  poster={`/api/references/${selectedRef.reference_id}/thumbnail`}
                  controls
                  className="w-full rounded-lg bg-black object-contain max-h-[60vh]"
                />
                
                <div className="mt-6 w-full space-y-4 rounded-lg border bg-white p-4 shadow-sm text-sm">
                  <h3 className="font-medium text-gray-900">Technical Metadata</h3>
                  <div className="grid grid-cols-2 gap-y-2 text-gray-600">
                    <span className="font-medium">Resolution:</span>
                    <span>{selectedRef.width} x {selectedRef.height}</span>
                    <span className="font-medium">Duration:</span>
                    <span>{selectedRef.duration_seconds.toFixed(2)}s</span>
                    <span className="font-medium">Frame Rate:</span>
                    <span>{selectedRef.frame_rate.toFixed(2)} fps</span>
                    <span className="font-medium">Video Codec:</span>
                    <span>{selectedRef.video_codec}</span>
                    <span className="font-medium">Status:</span>
                    <span className="capitalize text-green-600 font-medium">{selectedRef.analysis_status}</span>
                  </div>
                </div>

                <div className="mt-6 w-full space-y-4">
                  <button
                    onClick={() => analyzeMutation.mutate({ refId: selectedRef.reference_id })}
                    disabled={analyzeMutation.isPending || selectedRef.analysis_status === 'analyzing'}
                    className="w-full flex items-center justify-center gap-2 rounded bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Sparkles className="h-4 w-4" />
                    {analyzeMutation.isPending || selectedRef.analysis_status === 'analyzing'
                      ? 'Analyzing...'
                      : 'Generate AI Style Profile'}
                  </button>
                </div>
              </div>

              <div className="w-2/3 overflow-y-auto p-0 flex flex-col bg-white">
                <div className="flex border-b border-gray-200">
                  <button
                    className={`flex-1 py-4 px-6 text-sm font-medium text-center border-b-2 ${
                      activeTab === 'timeline' 
                        ? 'border-indigo-500 text-indigo-600' 
                        : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                    }`}
                    onClick={() => setActiveTab('timeline')}
                  >
                    Scene Timeline
                  </button>
                  <button
                    className={`flex-1 py-4 px-6 text-sm font-medium text-center border-b-2 ${
                      activeTab === 'analysis' 
                        ? 'border-indigo-500 text-indigo-600' 
                        : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                    }`}
                    onClick={() => setActiveTab('analysis')}
                  >
                    AI Style Profile
                  </button>
                </div>

                <div className="p-6">
                  {activeTab === 'timeline' && (
                    <>
                      {selectedRef.scene_timeline.length > 0 ? (
                        <div className="space-y-4">
                          {selectedRef.scene_timeline.map((scene, idx) => (
                            <div key={idx} className="flex gap-4 rounded-lg border p-4 bg-gray-50">
                              <div className="w-32 flex-shrink-0 flex items-center justify-center bg-gray-200 rounded aspect-video overflow-hidden">
                                {scene.representative_frame ? (
                                  <img
                                    src={`/api/references/${selectedRef.reference_id}/frames/${scene.representative_frame.split('/').pop()}`}
                                    alt={`Scene ${idx + 1}`}
                                    className="h-full w-full object-cover"
                                    loading="lazy"
                                  />
                                ) : (
                                  <Video className="h-6 w-6 text-gray-400" />
                                )}
                              </div>
                              <div className="flex flex-col justify-center">
                                <p className="font-medium text-gray-900">Scene {idx + 1}</p>
                                <p className="text-sm text-gray-500">
                                  {scene.start_seconds.toFixed(2)}s - {scene.end_seconds.toFixed(2)}s
                                </p>
                                <p className="text-sm text-gray-400 mt-1">
                                  Duration: {scene.duration_seconds.toFixed(2)}s
                                </p>
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-gray-500">No scenes detected.</p>
                      )}
                    </>
                  )}

                  {activeTab === 'analysis' && (
                    <>
                      {profiles.length > 0 ? (
                        <div className="space-y-8">
                          {profiles.map(profile => (
                            <div key={profile.profile_id} className="rounded-lg border bg-white shadow-sm overflow-hidden">
                              <div className="bg-gray-50 px-4 py-3 border-b flex justify-between items-center">
                                <div>
                                  <h3 className="font-medium text-gray-900">{profile.name}</h3>
                                  <p className="text-xs text-gray-500">Generated on {new Date(profile.created_at).toLocaleString()}</p>
                                </div>
                                <button
                                  onClick={() => setMatchingProfile(profile)}
                                  className="flex items-center gap-2 rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                                >
                                  <Wand2 className="h-3 w-3" />
                                  Match Media
                                </button>
                              </div>
                              <div className="p-4 space-y-6 text-sm">
                                <div>
                                  <h4 className="font-semibold text-gray-700 mb-2">Summary</h4>
                                  <p className="text-gray-600 leading-relaxed">{profile.summary}</p>
                                </div>
                                
                                <div className="grid grid-cols-2 gap-4">
                                  <div className="bg-indigo-50/50 p-3 rounded border border-indigo-100">
                                    <h4 className="font-semibold text-indigo-900 mb-2">Creative Direction</h4>
                                    <ul className="space-y-1 text-indigo-800">
                                      <li><span className="font-medium">Mood:</span> {profile.creative_direction.mood}</li>
                                      <li><span className="font-medium">Energy:</span> {profile.creative_direction.energy}</li>
                                      <li><span className="font-medium">Visual Style:</span> {profile.creative_direction.visual_style}</li>
                                      <li><span className="font-medium">Hook:</span> {profile.creative_direction.hook_type}</li>
                                    </ul>
                                  </div>
                                  <div className="bg-purple-50/50 p-3 rounded border border-purple-100">
                                    <h4 className="font-semibold text-purple-900 mb-2">Pacing</h4>
                                    <ul className="space-y-1 text-purple-800">
                                      <li><span className="font-medium">Density:</span> {profile.pacing.cut_density}</li>
                                      <li><span className="font-medium">Avg Shot:</span> {profile.pacing.average_shot_duration.toFixed(2)}s</li>
                                      <li><span className="font-medium">Min/Max:</span> {profile.pacing.minimum_shot_duration.toFixed(2)}s - {profile.pacing.maximum_shot_duration.toFixed(2)}s</li>
                                    </ul>
                                  </div>
                                </div>

                                <div>
                                  <h4 className="font-semibold text-gray-700 mb-2">Shot Sequence ({profile.shot_sequence.length})</h4>
                                  <div className="space-y-2">
                                    {profile.shot_sequence.map((shot, idx) => (
                                      <div key={idx} className="flex gap-4 border-l-2 border-indigo-200 pl-3 py-1">
                                        <div className="w-16 text-xs font-medium text-gray-500 whitespace-nowrap">
                                          {shot.start_seconds.toFixed(1)}s - {shot.end_seconds.toFixed(1)}s
                                        </div>
                                        <div>
                                          <p className="font-medium text-gray-900 text-xs">{shot.shot_type}</p>
                                          <p className="text-gray-600 text-xs mt-0.5">{shot.visual_description}</p>
                                          <div className="flex gap-2 mt-1">
                                            <span className="inline-flex items-center rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-medium text-blue-700">
                                              Role: {shot.editorial_role}
                                            </span>
                                            <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-0.5 text-[10px] font-medium text-gray-600">
                                              In: {shot.transition_in}
                                            </span>
                                          </div>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                                
                                {profile.limitations.length > 0 && (
                                  <div className="bg-yellow-50 text-yellow-800 p-3 rounded text-xs border border-yellow-200">
                                    <span className="font-semibold">Limitations:</span> {profile.limitations.join("; ")}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="flex flex-col items-center justify-center py-12 text-center">
                          <Sparkles className="h-10 w-10 text-gray-300 mb-3" />
                          <p className="text-gray-500 font-medium">No Style Profile exists yet.</p>
                          <p className="text-sm text-gray-400 mt-1 max-w-sm">
                            Generate an AI style profile to extract reusable editing instructions, mood, and pacing from this reference.
                          </p>
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {matchingProfile && (
        <div className="fixed inset-0 z-50 flex flex-col bg-gray-100">
          <div className="flex items-center justify-between border-b bg-white px-6 py-4 shadow-sm">
            <h2 className="text-xl font-semibold text-gray-900 truncate pr-4">Assignment: {matchingProfile.name}</h2>
            <button
              onClick={() => setMatchingProfile(null)}
              className="rounded p-2 hover:bg-gray-100"
            >
              <X className="h-5 w-5 text-gray-500" />
            </button>
          </div>
          <div className="flex-1 overflow-hidden">
            <ReferenceMatchingWorkspace profile={matchingProfile} onEdlGenerated={onEdlGenerated} />
          </div>
        </div>
      )}
    </div>
  );
}
