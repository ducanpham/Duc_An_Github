import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type ParameterGroup = {
  scale: number;
  damping: number;
  frequency: number;
}

export type MCAConfig = {
  translational: {
    surge: ParameterGroup;
    sway: ParameterGroup;
    heave: ParameterGroup;
  };
  rotational: {
    roll: ParameterGroup;
    pitch: ParameterGroup;
    yaw: ParameterGroup;
  };
  tiltCoordination: {
    surgePitch: ParameterGroup;
    swayRoll: ParameterGroup;
  };
}

const defaultGroup: ParameterGroup = { scale: 1.0, damping: 1.0, frequency: 1.0 };

export const defaultBaseConfig: MCAConfig = {
  translational: {
    surge: { ...defaultGroup }, sway: { ...defaultGroup }, heave: { ...defaultGroup }
  },
  rotational: {
    roll: { ...defaultGroup }, pitch: { ...defaultGroup }, yaw: { ...defaultGroup }
  },
  tiltCoordination: {
    surgePitch: { ...defaultGroup }, swayRoll: { ...defaultGroup }
  }
}

export type EvaluationRecord = {
  id: string;
  timestamp: string;
  baseConfig: MCAConfig;
  tunedPaths: string[];
  variantAOverrides: Record<string, number>;
  variantBOverrides: Record<string, number>;
  betterVariant: 'A' | 'B' | 'Equal';
  syncScore: number; // 1-7
  falseCueScore: number; // 1-7
  miscScore: number; // 0-6
}

export type CostFunctionWeights = {
  rmse: number;
  falseCue: number;
  phaseLag: number;
  workspacePenalty: number;
  angularVelocityLimit: number;
  angularAccelLimit: number;
  translationSimulationRatio: number;
}

type StoreState = {
  baseConfig: MCAConfig;
  tunedPaths: string[]; // e.g. ["translational.surge.scale", "rotational.pitch.damping"]
  delegatedPaths: string[]; // paths delegated to tester for manual tuning
  variantAOverrides: Record<string, number>;
  variantBOverrides: Record<string, number>;
  
  costWeights: CostFunctionWeights;
  psoHistory: { iteration: number, bestCost: number }[];

  evaluationState: 'idle' | 'running_a' | 'running_b' | 'evaluating' | 'guided_tuning';
  logs: EvaluationRecord[];

  setBaseConfig: (config: MCAConfig) => void;
  updateBaseConfigParam: (path: string, value: number) => void;
  toggleTunedPath: (path: string) => void;
  toggleDelegatedPath: (path: string) => void;
  setVariantAOverride: (path: string, value: number) => void;
  setVariantBOverride: (path: string, value: number) => void;
  setCostWeights: (weights: CostFunctionWeights) => void;
  setPsoHistory: (history: { iteration: number, bestCost: number }[]) => void;
  
  startSession: () => void;
  startGuidedTuning: () => void;
  setEvaluationState: (state: 'idle' | 'running_a' | 'running_b' | 'evaluating' | 'guided_tuning') => void;
  submitEvaluation: (record: Omit<EvaluationRecord, 'id' | 'timestamp' | 'baseConfig' | 'tunedPaths' | 'variantAOverrides' | 'variantBOverrides'>) => void;
  clearLogs: () => void;
}

export const useStore = create<StoreState>()(
  persist(
    (set, get) => ({
      baseConfig: defaultBaseConfig,
      tunedPaths: [],
      delegatedPaths: [],
      variantAOverrides: {},
      variantBOverrides: {},
      
      costWeights: { 
        rmse: 1.0, 
        falseCue: 1.0, 
        phaseLag: 1.0, 
        workspacePenalty: 1.0,
        angularVelocityLimit: 0.1,
        angularAccelLimit: 0.2,
        translationSimulationRatio: 0.4
      },
      psoHistory: [],

      evaluationState: 'idle',
      logs: [],

      setBaseConfig: (config) => set({ baseConfig: config }),
      updateBaseConfigParam: (path, value) => set((state) => {
        const parts = path.split('.');
        if (parts.length !== 3) return state;
        const newConfig = JSON.parse(JSON.stringify(state.baseConfig));
        newConfig[parts[0]][parts[1]][parts[2]] = value;
        return { baseConfig: newConfig };
      }),
      toggleTunedPath: (path) => set((state) => ({
        tunedPaths: state.tunedPaths.includes(path) ? state.tunedPaths.filter(p => p !== path) : [...state.tunedPaths, path]
      })),
      toggleDelegatedPath: (path) => set((state) => ({
        delegatedPaths: state.delegatedPaths.includes(path) ? state.delegatedPaths.filter(p => p !== path) : [...state.delegatedPaths, path]
      })),
      setVariantAOverride: (path, value) => set((state) => ({
        variantAOverrides: { ...state.variantAOverrides, [path]: value }
      })),
      setVariantBOverride: (path, value) => set((state) => ({
        variantBOverrides: { ...state.variantBOverrides, [path]: value }
      })),
      setCostWeights: (weights) => set({ costWeights: weights }),
      setPsoHistory: (history) => set({ psoHistory: history }),
      
      startSession: () => set({ evaluationState: 'running_a' }),
      startGuidedTuning: () => set({ evaluationState: 'guided_tuning' }),
      setEvaluationState: (state) => set({ evaluationState: state }),
      
      submitEvaluation: (partialRecord) => set((state) => {
        const newRecord: EvaluationRecord = {
          ...partialRecord,
          id: crypto.randomUUID(),
          timestamp: new Date().toISOString(),
          baseConfig: state.baseConfig,
          tunedPaths: state.tunedPaths,
          variantAOverrides: state.variantAOverrides,
          variantBOverrides: state.variantBOverrides,
        };
        return { 
          logs: [...state.logs, newRecord],
          evaluationState: 'idle' 
        };
      }),
      clearLogs: () => set({ logs: [] })
    }),
    {
      name: 'mca-storage',
    }
  )
)
