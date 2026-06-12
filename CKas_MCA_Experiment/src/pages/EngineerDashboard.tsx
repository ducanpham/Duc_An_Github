import { useState, useEffect } from "react"
import { useStore, type ParameterGroup, type MCAConfig } from "@/store/useStore"
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Checkbox } from "@/components/ui/checkbox"
import { Button } from "@/components/ui/button"
import { QRCodeSVG } from 'qrcode.react'

function ParameterInput({ 
  label, value, onChange,
  isTuned, onTuneToggle, variantA, variantB, onChangeA, onChangeB,
  isDelegated, onDelegateToggle
}: { 
  label: string; value: number; onChange: (val: number) => void;
  isTuned: boolean; onTuneToggle: () => void;
  variantA: number; variantB: number; onChangeA: (val: number) => void; onChangeB: (val: number) => void;
  isDelegated: boolean; onDelegateToggle: () => void;
}) {
  return (
    <div className="grid grid-cols-12 gap-4 items-center py-3 border-b last:border-0">
      <div className="col-span-3 flex items-center gap-2">
        <Label className="font-semibold">{label}</Label>
      </div>
      
      <div className="col-span-9 flex flex-col gap-2">
        <div className="flex items-center gap-4">
          <Label className="w-12 text-muted-foreground">Base:</Label>
          <Input type="number" step="0.1" value={value} onChange={(e) => onChange(parseFloat(e.target.value))} className="w-24" />
          
          <div className="flex items-center gap-2 ml-4">
            <Checkbox checked={isTuned} onCheckedChange={onTuneToggle} id={`tune-${label}`} />
            <Label htmlFor={`tune-${label}`} className="text-sm">A/B Tune</Label>
          </div>
          <div className="flex items-center gap-2 ml-4">
            <Checkbox checked={isDelegated} onCheckedChange={onDelegateToggle} id={`del-${label}`} />
            <Label htmlFor={`del-${label}`} className="text-sm">Delegate to Mobile</Label>
          </div>
        </div>

        {isTuned && (
          <div className="flex items-center gap-4 bg-muted/30 p-2 rounded-md mt-1">
            <Label className="w-12 text-primary text-xs font-bold">Var A:</Label>
            <Input type="number" step="0.1" value={variantA} onChange={(e) => onChangeA(parseFloat(e.target.value))} className="w-20 h-7 text-xs border-primary/50" />
            <Label className="w-12 text-secondary text-xs font-bold ml-4">Var B:</Label>
            <Input type="number" step="0.1" value={variantB} onChange={(e) => onChangeB(parseFloat(e.target.value))} className="w-20 h-7 text-xs border-secondary-foreground/50" />
          </div>
        )}
      </div>
    </div>
  )
}

function GroupPanel({ title, groupKey, configSection }: { title: string; groupKey: keyof MCAConfig; configSection: Record<string, ParameterGroup> }) {
  const store = useStore()
  
  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {Object.entries(configSection).map(([axisName, params]) => (
          <div key={axisName} className="mb-6 last:mb-0">
            <h4 className="text-sm font-bold uppercase tracking-wider mb-2 text-muted-foreground">{axisName}</h4>
            <div className="bg-card border rounded-md p-4 shadow-sm">
              {Object.keys(params).map((paramName) => {
                const path = `${groupKey}.${axisName}.${paramName}`
                return (
                  <ParameterInput
                    key={paramName}
                    label={paramName}
                    value={(params as any)[paramName]}
                    onChange={(val) => {
                      const newConfig = { ...store.baseConfig };
                      (newConfig[groupKey] as any)[axisName][paramName] = val;
                      store.setBaseConfig(newConfig);
                    }}
                    isTuned={store.tunedPaths.includes(path)}
                    onTuneToggle={() => store.toggleTunedPath(path)}
                    variantA={store.variantAOverrides[path] ?? (params as any)[paramName]}
                    variantB={store.variantBOverrides[path] ?? (params as any)[paramName]}
                    onChangeA={(val) => store.setVariantAOverride(path, val)}
                    onChangeB={(val) => store.setVariantBOverride(path, val)}
                    isDelegated={store.delegatedPaths.includes(path)}
                    onDelegateToggle={() => store.toggleDelegatedPath(path)}
                  />
                )
              })}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

function CostFunctionConfig() {
  const store = useStore();
  const { costWeights } = store;

  return (
    <Card className="mb-6 border-primary/20">
      <CardHeader className="pb-3">
        <CardTitle className="text-lg">PSO Cost Function Weights</CardTitle>
        <CardDescription>Assign weights to optimize parameters via PSO on Mobile.</CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { key: 'rmse', label: 'RMSE Weight' },
          { key: 'falseCue', label: 'False Cues Weight' },
          { key: 'phaseLag', label: 'Phase Lag Weight' },
          { key: 'workspacePenalty', label: 'Workspace Penalty' },
          { key: 'angularVelocityLimit', label: 'Ang. Vel. Limit (rad/s)' },
          { key: 'angularAccelLimit', label: 'Ang. Accel. Limit (rad/s²)' },
          { key: 'translationSimulationRatio', label: 'Transl. Sim. Ratio (>)' }
        ].map(w => (
          <div key={w.key} className="space-y-1">
            <Label className="text-xs">{w.label}</Label>
            <Input 
              type="number" step="0.1" 
              value={(costWeights as any)[w.key]} 
              onChange={(e) => store.setCostWeights({ ...costWeights, [w.key]: parseFloat(e.target.value) })} 
            />
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

export default function EngineerDashboard() {
  const store = useStore()
  const [localIp, setLocalIp] = useState(window.location.hostname);
  const [showQr, setShowQr] = useState(false);

  const shareUrl = `http://${localIp}:${window.location.port}/tester`;

  return (
    <div className="max-w-6xl mx-auto pb-12">
      <div className="flex justify-between items-start mb-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Engineer Dashboard</h1>
          <p className="text-muted-foreground">Configure Washout Filter parameters, Cost Functions and start sessions.</p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <div className="flex items-center gap-4">
            <Button variant="outline" onClick={() => setShowQr(!showQr)}>Share with Mobile</Button>
            <Button 
              size="lg"
              onClick={() => store.startGuidedTuning()}
              disabled={store.evaluationState !== 'idle' && store.evaluationState !== 'guided_tuning'}
              variant="secondary"
            >
              Start Guided Tuning
            </Button>
            <Button 
              size="lg"
              onClick={() => store.startSession()}
              disabled={store.evaluationState !== 'idle'}
            >
              Start A/B Test Session
            </Button>
          </div>
          <div className="text-sm font-medium mt-2">
            Status: <span className={store.evaluationState !== 'idle' ? "text-primary font-bold" : "text-muted-foreground"}>
              {store.evaluationState === 'idle' ? 'Ready' : `Session Active (${store.evaluationState})`}
            </span>
          </div>
        </div>
      </div>

      {showQr && (
        <Card className="mb-6 bg-muted/30 border-dashed">
          <CardContent className="flex items-center justify-between p-6">
            <div>
              <h3 className="font-bold text-lg">Tester Interface URL</h3>
              <p className="text-muted-foreground mb-4">Ensure your tablet is on the same Wi-Fi network.</p>
              <div className="flex gap-2">
                <Input value={shareUrl} readOnly className="w-80" />
                <Button variant="secondary" onClick={() => navigator.clipboard.writeText(shareUrl)}>Copy</Button>
              </div>
            </div>
            <div className="bg-white p-2 rounded-xl shadow-sm">
              <QRCodeSVG value={shareUrl} size={120} />
            </div>
          </CardContent>
        </Card>
      )}

      <CostFunctionConfig />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div>
          <GroupPanel title="Translational Channels" groupKey="translational" configSection={store.baseConfig.translational} />
          <GroupPanel title="Tilt Coordination" groupKey="tiltCoordination" configSection={store.baseConfig.tiltCoordination} />
        </div>
        <div>
          <GroupPanel title="Rotational Channels" groupKey="rotational" configSection={store.baseConfig.rotational} />
        </div>
      </div>
    </div>
  )
}
