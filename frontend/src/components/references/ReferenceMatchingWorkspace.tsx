import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Save, Music, Sparkles } from 'lucide-react';
import { api } from '../../api/client';
import type { 
  ReferenceStyleProfile, 
  ReferenceAssignmentProject,
  ShotMatchScore
} from '../../types/api';

interface Props {
  onEdlGenerated?: (edl: any) => void;
  profile: ReferenceStyleProfile;
}

export function ReferenceMatchingWorkspace({ profile, onEdlGenerated }: Props) {
  const queryClient = useQueryClient();
  const [project, setProject] = useState<ReferenceAssignmentProject | null>(null);
  const [selectedShotIndex, setSelectedShotIndex] = useState<number | null>(null);
  
  // Fetch existing project for this profile if it exists
  const { data: projects = [] } = useQuery<ReferenceAssignmentProject[]>({
    queryKey: ['referenceProjects'],
    queryFn: api.listReferenceProjects,
  });

  const { data: library } = useQuery({
    queryKey: ['library'],
    queryFn: () => api.getLibrary(),
  });

  const { data: matchRecommendations } = useQuery<Record<number, ShotMatchScore[]>>({
    queryKey: ['referenceMatch', profile.profile_id],
    queryFn: () => api.matchReferenceProfile(profile.profile_id),
  });

  useEffect(() => {
    if (projects.length > 0) {
      const existing = projects.find(p => p.profile_id === profile.profile_id);
      if (existing) {
        setProject(existing);
        return;
      }
    }
    // Initialize a new empty project in state
    setProject({
      project_id: '', // Will be assigned on save
      profile_id: profile.profile_id,
      name: `${profile.name} (Assignment)`,
      assignments: profile.shot_sequence.map(shot => ({
        shot_index: shot.shot_index,
        asset_hash: null,
        source_start_seconds: null,
        source_end_seconds: null,
        crop_mode: 'fill',
        user_selected: false,
        recommendation_score: null,
        recommendation_reasons: [],
        notes: null
      })),
      audio_hash: null
    });
  }, [projects, profile]);

  const saveMutation = useMutation({
    mutationFn: async (proj: ReferenceAssignmentProject) => {
      if (proj.project_id) {
        return await api.updateReferenceProject(proj.project_id, proj);
      }
      return await api.createReferenceProject(proj);
    },
    onSuccess: (saved) => {
      setProject(saved);
      queryClient.invalidateQueries({ queryKey: ['referenceProjects'] });
    },
  });

  const generateMutation = useMutation({
    mutationFn: async () => {
      if (!project) throw new Error('No assignment project loaded');
      // Persist first so generate always has a real project_id (create if needed).
      const saved = await saveMutation.mutateAsync(project);
      return await api.generateReferenceEdl(saved.project_id, {
        project_id: saved.project_id,
        target_duration_sec: 15,
        objective: 'Create an engaging reel matching the reference style.',
      });
    },
    onSuccess: (res) => {
      if (onEdlGenerated) onEdlGenerated(res.edl);
    },
  });

  const handleAssign = (shotIndex: number, clipHash: string, score: number | null, reasons: string[], isManual: boolean = false) => {
    if (!project) return;
    setProject(prev => {
      if (!prev) return prev;
      const next = { ...prev };
      next.assignments = next.assignments.map(a => {
        if (a.shot_index === shotIndex) {
          return {
            ...a,
            asset_hash: clipHash,
            recommendation_score: score,
            recommendation_reasons: reasons,
            user_selected: isManual
          };
        }
        return a;
      });
      return next;
    });
  };

  const handleClear = (shotIndex: number) => {
    if (!project) return;
    setProject(prev => {
      if (!prev) return prev;
      const next = { ...prev };
      next.assignments = next.assignments.map(a => 
        a.shot_index === shotIndex 
          ? { ...a, asset_hash: null, source_start_seconds: null, source_end_seconds: null, recommendation_score: null, recommendation_reasons: [], user_selected: false } 
          : a
      );
      return next;
    });
  };

  const handleTrimChange = (shotIndex: number, field: 'source_start_seconds' | 'source_end_seconds', value: number | null) => {
    setProject(prev => {
      if (!prev) return prev;
      const next = { ...prev };
      next.assignments = next.assignments.map(a => 
        a.shot_index === shotIndex ? { ...a, [field]: value } : a
      );
      return next;
    });
  };

  if (!project) return <div className="p-8 text-center text-gray-500">Loading workspace...</div>;

  return (
    <div className="flex h-full w-full flex-col bg-white">
      <div className="flex items-center justify-between border-b px-6 py-4">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">Media Assignment</h2>
          <p className="text-sm text-gray-500">Map library assets to the reference structure.</p>
        </div>
          <div className="flex items-center gap-4">
            {library?.audio_tracks && library.audio_tracks.length > 0 && (
              <div className="flex items-center gap-2">
                <Music className="w-4 h-4 text-gray-500" />
                <select 
                  className="text-sm border-gray-300 rounded focus:ring-indigo-500 focus:border-indigo-500 py-1.5"
                  value={project.audio_hash || ''}
                  onChange={(e) => setProject({ ...project, audio_hash: e.target.value || null })}
                >
                  <option value="">No Background Music</option>
                  {library.audio_tracks.map(track => (
                    <option key={track.beat_map.audio_hash} value={track.beat_map.audio_hash}>
                      {track.beat_map.filename} ({(track.beat_map.duration_sec / 60).toFixed(1)}m)
                    </option>
                  ))}
                </select>
              </div>
            )}
              <button
                onClick={() => generateMutation.mutate()}
                disabled={generateMutation.isPending || saveMutation.isPending}
                className="flex items-center gap-2 rounded bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {generateMutation.isPending ? "Generating..." : "Generate EDL"}
              </button>
              <button
              onClick={() => {
                if (!project) return;
                saveMutation.mutate(project, {
                  onSuccess: () => alert('Assignments saved successfully!'),
                });
              }}
              disabled={saveMutation.isPending}
              className="flex items-center gap-2 rounded bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Save className="h-4 w-4" />
              {saveMutation.isPending ? 'Saving...' : 'Save Workspace'}
            </button>
          </div>
        </div>

      <div className="flex flex-1 overflow-hidden">
        {/* Left Panel: Shot Sequence */}
        <div className="w-1/2 overflow-y-auto border-r bg-gray-50 p-6 space-y-4">
          <h3 className="font-medium text-gray-900 mb-2">Reference Shots</h3>
          {profile.shot_sequence.map(shot => {
            const assignment = project.assignments.find(a => a.shot_index === shot.shot_index);
            const isAssigned = !!assignment?.asset_hash;
            
            return (
              <div 
                key={shot.shot_index} 
                onClick={() => setSelectedShotIndex(shot.shot_index)}
                className={`rounded-lg border p-4 shadow-sm cursor-pointer transition-colors ${
                  selectedShotIndex === shot.shot_index ? 'ring-2 ring-indigo-500 bg-indigo-50' : 
                  isAssigned ? 'border-green-300 bg-white' : 'border-gray-200 bg-white hover:bg-gray-50'
                }`}
              >
                <div className="flex justify-between items-start mb-3">
                  <div>
                    <h4 className="font-semibold text-gray-900">Shot {shot.shot_index + 1}</h4>
                    <p className="text-xs text-gray-500">Duration: {shot.duration_seconds.toFixed(2)}s | Role: {shot.editorial_role}</p>
                  </div>
                  {isAssigned && (
                    <span className="flex items-center text-xs font-medium text-green-600">
                      <CheckCircle2 className="w-4 h-4 mr-1" />
                      Assigned
                    </span>
                  )}
                </div>
                <p className="text-sm text-gray-700 mb-4">{shot.visual_description}</p>
                
                <div className="bg-white/50 p-3 rounded border">
                  {isAssigned ? (
                    <div className="flex flex-col gap-3">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <img 
                            src={`/api/media/thumbnails/${assignment.asset_hash}`} 
                            className="w-16 h-16 object-cover rounded bg-gray-200"
                          />
                          <div className="text-sm">
                            <p className="font-medium text-gray-900 truncate max-w-[200px]">
                              {library?.clips.find(c => c.manifest.clip_hash === assignment.asset_hash)?.manifest.filename}
                            </p>
                            {assignment.recommendation_score && (
                              <p className="text-xs text-gray-500 mt-1">Match Score: {assignment.recommendation_score}</p>
                            )}
                          </div>
                        </div>
                        <button 
                          onClick={(e) => { e.stopPropagation(); handleClear(shot.shot_index); }}
                          className="text-xs text-red-600 hover:text-red-700 font-medium px-2 py-1 bg-red-50 rounded"
                        >
                          Remove
                        </button>
                      </div>
                      
                      {/* Trim Inputs */}
                      <div className="flex items-center gap-4 text-xs">
                        <div className="flex items-center gap-2">
                          <label className="text-gray-500 font-medium">Trim Start (s)</label>
                          <input 
                            type="number" 
                            step="0.1" 
                            min="0"
                            className="w-20 rounded border-gray-300 py-1 text-xs"
                            value={assignment.source_start_seconds ?? ''}
                            onChange={(e) => handleTrimChange(shot.shot_index, 'source_start_seconds', e.target.value ? parseFloat(e.target.value) : null)}
                          />
                        </div>
                        <div className="flex items-center gap-2">
                          <label className="text-gray-500 font-medium">Trim End (s)</label>
                          <input 
                            type="number" 
                            step="0.1" 
                            min="0"
                            className="w-20 rounded border-gray-300 py-1 text-xs"
                            value={assignment.source_end_seconds ?? ''}
                            onChange={(e) => handleTrimChange(shot.shot_index, 'source_end_seconds', e.target.value ? parseFloat(e.target.value) : null)}
                          />
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="text-sm text-gray-500 italic text-center py-2">No asset assigned.</p>
                  )}
                </div>
                
                {/* Recommendations */}
                {!isAssigned && matchRecommendations && matchRecommendations[shot.shot_index] && (
                  <div className="mt-4">
                    <h5 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Suggested Matches</h5>
                    <div className="flex gap-2 overflow-x-auto pb-2">
                      {matchRecommendations[shot.shot_index].map((rec) => {
                        const clip = library?.clips.find(c => c.manifest.clip_hash === rec.clip_hash);
                        if (!clip) return null;
                        return (
                          <div 
                            key={rec.clip_hash}
                            className="flex-shrink-0 w-32 border rounded overflow-hidden cursor-pointer hover:border-indigo-500 group"
                            onClick={() => handleAssign(shot.shot_index, rec.clip_hash, rec.score, rec.reasons, false)}
                          >
                            <div className="relative aspect-[9/16] bg-gray-100">
                              <img src={`/api/media/thumbnails/${rec.clip_hash}`} className="w-full h-full object-cover" />
                              <div className="absolute inset-0 bg-indigo-600/0 group-hover:bg-indigo-600/10 transition-colors" />
                            </div>
                            <div className="p-2 text-xs">
                              <p className="truncate font-medium text-gray-900">{clip.manifest.filename}</p>
                              <p className="text-indigo-600 font-medium">Score: {rec.score}</p>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        
        {/* Right Panel: Manual Media Library */}
        <div className="w-1/2 bg-white p-6 overflow-y-auto">
          <h3 className="font-medium text-gray-900 mb-2">Available Library Assets</h3>
          <p className="text-xs text-gray-500 mb-4">Click a shot on the left, then click an asset below to assign it manually.</p>
          <div className="grid grid-cols-3 gap-4">
            {library?.clips.map(clip => (
              <div 
                key={clip.manifest.clip_hash} 
                onClick={() => {
                  if (selectedShotIndex !== null) {
                    handleAssign(selectedShotIndex, clip.manifest.clip_hash, null, ["Manually assigned by user"], true);
                  } else {
                    alert("Please select a shot sequence on the left first.");
                  }
                }}
                className={`border rounded overflow-hidden shadow-sm cursor-pointer transition-shadow hover:shadow-md ${
                  selectedShotIndex !== null ? 'hover:border-indigo-500' : ''
                }`}
              >
                <div className="relative aspect-[9/16] bg-gray-100">
                  <img src={`/api/media/thumbnails/${clip.manifest.clip_hash}`} className="w-full h-full object-cover" />
                </div>
                <div className="p-2 text-xs">
                  <p className="truncate font-medium text-gray-900">{clip.manifest.filename}</p>
                  <p className="text-gray-500 truncate">{clip.manifest.scene_tag}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}



