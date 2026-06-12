import { useState } from "react"
import { useStore } from "@/store/useStore"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { Slider } from "@/components/ui/slider"
import { runIterativePSO } from "@/lib/pso"

export default function TesterInterface() {
  const store = useStore()
  
  const [betterVariant, setBetterVariant] = useState<'A' | 'B' | 'Equal'>('Equal')
  const [syncScore, setSyncScore] = useState(4)
  const [falseCueScore, setFalseCueScore] = useState(4)
  const [miscScore, setMiscScore] = useState(0)

  // For Guided Tuning
  const [localTuningValues, setLocalTuningValues] = useState<Record<string, number>>({})

  // Initialize local tuning values when entering guided_tuning
  if (store.evaluationState === 'guided_tuning' && Object.keys(localTuningValues).length === 0 && store.delegatedPaths.length > 0) {
    const initialVals: Record<string, number> = {};
    store.delegatedPaths.forEach(path => {
      const parts = path.split('.');
      initialVals[path] = (store.baseConfig as any)[parts[0]][parts[1]][parts[2]];
    });
    setLocalTuningValues(initialVals);
  }

  const handleRunPSO = () => {
    const { suggested, history } = runIterativePSO(localTuningValues, store.costWeights, 20, 50);
    setLocalTuningValues(suggested);
    store.setPsoHistory(history);
    // Apply immediately to base config
    Object.entries(suggested).forEach(([path, value]) => {
      store.updateBaseConfigParam(path, value);
    });
  }

  const handleLocalTuneChange = (path: string, value: number) => {
    setLocalTuningValues(prev => ({ ...prev, [path]: value }));
    store.updateBaseConfigParam(path, value);
  }

  if (store.evaluationState === 'idle') {
    return (
      <div className="flex flex-col items-center justify-center min-h-[80vh] px-4">
        <h1 className="text-4xl font-bold text-muted-foreground mb-4 text-center">Waiting for Engineer...</h1>
        <p className="text-xl text-center text-muted-foreground max-w-lg">
          Please wait for the engineer to configure the Washout Filter and start a new test session.
        </p>
      </div>
    )
  }

  if (store.evaluationState === 'running_a') {
    return (
      <div className="flex flex-col items-center justify-center min-h-[80vh] gap-8 px-4">
        <h1 className="text-5xl font-bold text-primary text-center">Run Variant A</h1>
        <p className="text-2xl text-center max-w-xl">Please perform the designated maneuvers on the simulator using configuration A.</p>
        <Button size="lg" className="h-24 px-12 text-3xl mt-8 w-full max-w-md" onClick={() => store.setEvaluationState('running_b')}>
          Completed Run A
        </Button>
      </div>
    )
  }

  if (store.evaluationState === 'running_b') {
    return (
      <div className="flex flex-col items-center justify-center min-h-[80vh] gap-8 px-4">
        <h1 className="text-5xl font-bold text-secondary-foreground text-center">Run Variant B</h1>
        <p className="text-2xl text-center max-w-xl">Please perform the designated maneuvers on the simulator using configuration B.</p>
        <Button size="lg" variant="secondary" className="h-24 px-12 text-3xl mt-8 w-full max-w-md" onClick={() => store.setEvaluationState('evaluating')}>
          Completed Run B
        </Button>
      </div>
    )
  }

  if (store.evaluationState === 'guided_tuning') {
    return (
      <div className="max-w-2xl mx-auto pb-24 px-4 pt-4">
        <div className="flex justify-between items-center mb-6">
          <h1 className="text-3xl font-bold">Guided Tuning</h1>
          <Button onClick={handleRunPSO} variant="outline" className="border-primary text-primary font-bold">
            💡 PSO Suggest
          </Button>
        </div>

        <p className="text-muted-foreground mb-6">Adjust the parameters below to find the best motion feeling. Your changes apply immediately.</p>

        {store.delegatedPaths.length === 0 ? (
          <div className="text-center p-8 bg-muted rounded-xl">
            No parameters delegated by engineer.
          </div>
        ) : (
          <div className="space-y-6 mb-12">
            {store.delegatedPaths.map(path => {
              const name = path.split('.').slice(-2).join(' ').toUpperCase();
              const val = localTuningValues[path] || 0;
              const max = path.includes('frequency') ? 5 : 2;
              return (
                <Card key={path} className="p-6">
                  <div className="flex justify-between mb-4">
                    <Label className="text-lg font-bold">{name}</Label>
                    <span className="text-lg font-mono text-primary">{val.toFixed(2)}</span>
                  </div>
                  <Slider 
                    min={0.1} max={max} step={0.05} 
                    value={[val]} 
                    onValueChange={([v]) => handleLocalTuneChange(path, v)} 
                    className="py-4" 
                  />
                </Card>
              )
            })}
          </div>
        )}

        <Card className="mb-8 p-6 shadow-lg border-2">
          <h2 className="text-2xl font-semibold mb-6">Evaluation</h2>
          
          <div className="mb-8">
            <p className="mb-4 text-lg font-medium">Synchronization</p>
            <Slider min={1} max={7} step={1} value={[syncScore]} onValueChange={([v]) => setSyncScore(v)} className="py-4" />
            <div className="text-center mt-2 text-2xl font-bold text-primary">{syncScore}</div>
          </div>

          <div>
            <p className="mb-4 text-lg font-medium">False Cues</p>
            <Slider min={1} max={7} step={1} value={[falseCueScore]} onValueChange={([v]) => setFalseCueScore(v)} className="py-4" />
            <div className="text-center mt-2 text-2xl font-bold text-primary">{falseCueScore}</div>
          </div>
        </Card>

        <Button 
          size="lg" 
          className="w-full h-20 text-2xl sticky bottom-4 shadow-2xl"
          onClick={() => {
            store.submitEvaluation({
              betterVariant: 'Equal', // N/A for single tuning
              syncScore,
              falseCueScore,
              miscScore
            });
            setLocalTuningValues({});
          }}
        >
          Finish & Submit
        </Button>
      </div>
    )
  }

  // Evaluating state (A/B Test)
  return (
    <div className="max-w-2xl mx-auto pb-24 px-4 pt-4">
      <h1 className="text-4xl font-bold mb-8 text-center">Subjective Evaluation</h1>
      
      <Card className="mb-8 p-6 shadow-lg border-2">
        <h2 className="text-2xl font-semibold mb-6">1. Pairwise Comparison</h2>
        <p className="mb-6 text-lg">Which run felt more synchronized and realistic?</p>
        <RadioGroup value={betterVariant} onValueChange={(v: any) => setBetterVariant(v)} className="flex flex-col gap-4">
          <Label className="flex items-center gap-4 p-4 border rounded-xl hover:bg-muted/50 cursor-pointer text-xl">
            <RadioGroupItem value="A" className="w-6 h-6" /> Variant A was better
          </Label>
          <Label className="flex items-center gap-4 p-4 border rounded-xl hover:bg-muted/50 cursor-pointer text-xl">
            <RadioGroupItem value="B" className="w-6 h-6" /> Variant B was better
          </Label>
          <Label className="flex items-center gap-4 p-4 border rounded-xl hover:bg-muted/50 cursor-pointer text-xl">
            <RadioGroupItem value="Equal" className="w-6 h-6" /> They felt about equal
          </Label>
        </RadioGroup>
      </Card>

      <Card className="mb-8 p-6 shadow-lg border-2">
        <h2 className="text-2xl font-semibold mb-6">2. Likert Scales (7-point)</h2>
        
        <div className="mb-8">
          <p className="mb-4 text-lg font-medium">Synchronization: "The motion perfectly matched the visuals."</p>
          <div className="flex justify-between text-sm text-muted-foreground mb-2 px-2">
            <span>1 (Strongly Disagree)</span>
            <span>4 (Neutral)</span>
            <span>7 (Strongly Agree)</span>
          </div>
          <Slider min={1} max={7} step={1} value={[syncScore]} onValueChange={([v]) => setSyncScore(v)} className="py-4" />
          <div className="text-center mt-2 text-2xl font-bold text-primary">{syncScore}</div>
        </div>

        <div>
          <p className="mb-4 text-lg font-medium">False Cues: "I did NOT feel any contradictory or false motions."</p>
          <div className="flex justify-between text-sm text-muted-foreground mb-2 px-2">
            <span>1 (Strongly Disagree)</span>
            <span>4 (Neutral)</span>
            <span>7 (Strongly Agree)</span>
          </div>
          <Slider min={1} max={7} step={1} value={[falseCueScore]} onValueChange={([v]) => setFalseCueScore(v)} className="py-4" />
          <div className="text-center mt-2 text-2xl font-bold text-primary">{falseCueScore}</div>
        </div>
      </Card>

      <Card className="mb-12 p-6 shadow-lg border-2">
        <h2 className="text-2xl font-semibold mb-6">3. Motion Sickness (MISC)</h2>
        <p className="mb-6 text-lg">Rate your current level of motion sickness:</p>
        <RadioGroup value={miscScore.toString()} onValueChange={(v) => setMiscScore(parseInt(v))} className="flex flex-col gap-3">
          {[
            { v: 0, label: "0 - No problems" },
            { v: 1, label: "1 - Uneasiness (no specific symptoms)" },
            { v: 2, label: "2 - Mild symptoms (sweating, warmth)" },
            { v: 3, label: "3 - Mild nausea" },
            { v: 4, label: "4 - Moderate nausea" },
            { v: 5, label: "5 - Severe nausea" },
            { v: 6, label: "6 - Retching or vomiting" }
          ].map((item) => (
            <Label key={item.v} className="flex items-center gap-4 p-3 border rounded-xl hover:bg-muted/50 cursor-pointer text-lg">
              <RadioGroupItem value={item.v.toString()} className="w-5 h-5" /> {item.label}
            </Label>
          ))}
        </RadioGroup>
      </Card>

      <Button 
        size="lg" 
        className="w-full h-20 text-2xl sticky bottom-4 shadow-2xl"
        onClick={() => {
          store.submitEvaluation({
            betterVariant,
            syncScore,
            falseCueScore,
            miscScore
          });
          setBetterVariant('Equal');
          setSyncScore(4);
          setFalseCueScore(4);
          setMiscScore(0);
        }}
      >
        Submit Evaluation
      </Button>
    </div>
  )
}
