import { type CostFunctionWeights } from "@/store/useStore";

// Pseudo-PSO implementation for parameter suggestion
// In a real MCA, the cost function would evaluate a simulated trajectory.
// Here we use a heuristic cost function based on the engineer's weights.

export interface PSOHistory {
  iteration: number;
  bestCost: number;
}

export interface PSOResult {
  suggested: Record<string, number>;
  history: PSOHistory[];
}

function calculateHeuristicCost(
  values: Record<string, number>, 
  weights: CostFunctionWeights
): number {
  let cost = 0;
  
  Object.entries(values).forEach(([path, val]) => {
    if (path.includes('scale')) {
      // RMSE wants scale ~ 1.0. Workspace wants scale ~ 0.1
      // If scale < translationRatio, apply huge penalty
      if (path.includes('translational') && val < weights.translationSimulationRatio) {
        cost += 1000 * weights.workspacePenalty;
      }
      cost += weights.rmse * Math.pow(1.0 - val, 2) * 10;
      cost += weights.workspacePenalty * Math.pow(val, 2) * 5;
    } else if (path.includes('frequency')) {
      // False cue wants higher frequency. Phase lag wants lower.
      cost += weights.falseCue * Math.pow(1.0 / (val + 0.1), 2) * 5;
      cost += weights.phaseLag * Math.pow(val, 2) * 2;
    } else if (path.includes('damping')) {
      // Want damping ~ 1.0
      cost += weights.falseCue * Math.pow(1.0 - val, 2) * 10;
      if (path.includes('rotational')) {
         const targetDamping = 1.0 + (1.0 / (weights.angularVelocityLimit + weights.angularAccelLimit + 0.001)) * 0.05;
         cost += weights.falseCue * Math.pow(targetDamping - val, 2) * 15;
      }
    }
  });
  
  return cost;
}

export function runIterativePSO(
  currentValues: Record<string, number>,
  weights: CostFunctionWeights,
  numParticles: number = 20,
  maxIter: number = 50
): PSOResult {
  
  const keys = Object.keys(currentValues);
  if (keys.length === 0) return { suggested: {}, history: [] };

  const getBounds = (key: string) => {
    if (key.includes('damping')) return { min: 0.5, max: 2.0 };
    if (key.includes('frequency')) return { min: 0.5, max: 5.0 };
    if (key.includes('scale')) return { min: 0.1, max: 1.0 };
    return { min: 0.0, max: 1.0 };
  };

  // Initialize Swarm
  const swarm = Array.from({ length: numParticles }).map((_, idx) => {
    const position: Record<string, number> = {};
    const velocity: Record<string, number> = {};
    keys.forEach(k => {
      const b = getBounds(k);
      // Particle 0 is exactly the current values
      position[k] = idx === 0 ? currentValues[k] : b.min + Math.random() * (b.max - b.min);
      velocity[k] = (Math.random() - 0.5) * (b.max - b.min) * 0.1;
    });
    
    return {
      position,
      velocity,
      bestPosition: { ...position },
      bestCost: calculateHeuristicCost(position, weights)
    };
  });

  let globalBestPosition = { ...swarm[0].bestPosition };
  let globalBestCost = swarm[0].bestCost;

  // Find initial global best
  swarm.forEach(p => {
    if (p.bestCost < globalBestCost) {
      globalBestCost = p.bestCost;
      globalBestPosition = { ...p.bestPosition };
    }
  });

  const history: PSOHistory[] = [{ iteration: 0, bestCost: globalBestCost }];

  // PSO loop
  const w = 0.5; // Inertia
  const c1 = 1.5; // Cognitive
  const c2 = 1.5; // Social

  for (let i = 1; i <= maxIter; i++) {
    swarm.forEach(p => {
      keys.forEach(k => {
        const r1 = Math.random();
        const r2 = Math.random();
        p.velocity[k] = w * p.velocity[k] + 
                        c1 * r1 * (p.bestPosition[k] - p.position[k]) + 
                        c2 * r2 * (globalBestPosition[k] - p.position[k]);
                        
        p.position[k] += p.velocity[k];
        
        // Clamp
        const b = getBounds(k);
        p.position[k] = Math.max(b.min, Math.min(b.max, p.position[k]));
      });

      const currentCost = calculateHeuristicCost(p.position, weights);
      if (currentCost < p.bestCost) {
        p.bestCost = currentCost;
        p.bestPosition = { ...p.position };
        
        if (currentCost < globalBestCost) {
          globalBestCost = currentCost;
          globalBestPosition = { ...p.position };
        }
      }
    });

    history.push({ iteration: i, bestCost: globalBestCost });
  }

  // Round values
  keys.forEach(k => {
    globalBestPosition[k] = Math.round(globalBestPosition[k] * 100) / 100;
  });

  return {
    suggested: globalBestPosition,
    history
  };
}
