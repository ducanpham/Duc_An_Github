import { useState, useMemo } from "react"
import { useStore } from "@/store/useStore"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine } from "recharts"
import 'katex/dist/katex.min.css'
import { InlineMath, BlockMath } from 'react-katex'
import { getHighPassComplex, getLowPassComplex, stepResponseHP, stepResponseLP, magC, phaseC, normalizePhase, FilterParams, addC } from "@/lib/math"

export default function FilterAnalysis() {
  const store = useStore()
  const [channel, setChannel] = useState<'surge' | 'sway' | 'heave'>('surge')

  const hpParams = useMemo(() => store.baseConfig.translational[channel], [store.baseConfig, channel])
  
  // Tilt coordination is only for Surge (Pitch) and Sway (Roll)
  let lpParams: FilterParams | null = null;
  if (channel === 'surge') lpParams = store.baseConfig.tiltCoordination.pitch;
  if (channel === 'sway') lpParams = store.baseConfig.tiltCoordination.roll;

  // 1. Generate Transfer Function strings for KaTeX
  const hpString = `H_{HP}(s) = \\frac{${hpParams.scale} s^2}{s^2 + ${2 * hpParams.damping * hpParams.frequency}s + ${hpParams.frequency * hpParams.frequency}}`;
  const lpString = lpParams ? `H_{LP}(s) = \\frac{${lpParams.scale * lpParams.frequency * lpParams.frequency}}{s^2 + ${2 * lpParams.damping * lpParams.frequency}s + ${lpParams.frequency * lpParams.frequency}}` : '';

  // 2. Generate Step Response Data
  const stepData = useMemo(() => {
    const data = [];
    for (let t = 0; t <= 10; t += 0.1) {
      const hpVal = stepResponseHP(t, hpParams);
      const lpVal = lpParams ? stepResponseLP(t, lpParams) : 0;
      data.push({ time: t.toFixed(1), HP: hpVal, LP: lpVal, Total: hpVal + lpVal });
    }
    return data;
  }, [hpParams, lpParams])

  // 3. Generate Bode Plot Data
  const bodeData = useMemo(() => {
    const data = [];
    // Log space from 0.1 to 100 rad/s
    for (let w = 0.1; w <= 100; w *= 1.1) {
      const hpC = getHighPassComplex(w, hpParams);
      const lpC = lpParams ? getLowPassComplex(w, lpParams) : { r: 0, i: 0 };
      const totalC = addC(hpC, lpC);
      
      data.push({
        omega: w,
        logOmega: Math.log10(w),
        hpMag: 20 * Math.log10(magC(hpC) || 1e-10),
        hpPhase: normalizePhase(phaseC(hpC)),
        lpMag: lpParams ? 20 * Math.log10(magC(lpC) || 1e-10) : null,
        lpPhase: lpParams ? normalizePhase(phaseC(lpC)) : null,
        totalMag: 20 * Math.log10(magC(totalC) || 1e-10),
        totalPhase: normalizePhase(phaseC(totalC)),
      });
    }
    return data;
  }, [hpParams, lpParams])

  // 4. Calculate Flatten Bode Criterion (Sinacori) over band [0.5, 1.5]
  const sinacoriCriterion = useMemo(() => {
    let minMag = Infinity;
    let maxPhase = 0;
    
    // Sweep finely
    for (let w = 0.5; w <= 1.5; w += 0.05) {
      const hpC = getHighPassComplex(w, hpParams);
      const lpC = lpParams ? getLowPassComplex(w, lpParams) : { r: 0, i: 0 };
      const totalC = addC(hpC, lpC);
      
      const mag = magC(totalC);
      const phase = Math.abs(normalizePhase(phaseC(totalC)));
      
      if (mag < minMag) minMag = mag;
      if (phase > maxPhase) maxPhase = phase;
    }
    
    let fidelity = 'Low';
    let color = 'text-destructive';
    if (minMag >= 0.8 && maxPhase <= 15) {
      fidelity = 'High';
      color = 'text-green-500';
    } else if (minMag >= 0.5 && maxPhase <= 30) {
      fidelity = 'Medium';
      color = 'text-yellow-500';
    }

    return { sMin: minMag, phiMax: maxPhase, fidelity, color };
  }, [hpParams, lpParams])

  return (
    <div className="max-w-6xl mx-auto pb-12 space-y-6">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Filter Analysis</h1>
          <p className="text-muted-foreground">Mathematical deep-dive into Washout Filters and PSO convergence.</p>
        </div>
        <Select value={channel} onValueChange={(v: any) => setChannel(v)}>
          <SelectTrigger className="w-64">
            <SelectValue placeholder="Select Channel" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="surge">Surge (+ Pitch Tilt)</SelectItem>
            <SelectItem value="sway">Sway (+ Roll Tilt)</SelectItem>
            <SelectItem value="heave">Heave (No Tilt)</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Transfer Functions</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col items-center justify-center py-8">
            <div className="mb-6 w-full overflow-x-auto text-center">
              <span className="text-sm text-muted-foreground font-bold">Translational High-Pass</span>
              <BlockMath math={hpString} />
            </div>
            {lpParams && (
              <div className="w-full overflow-x-auto text-center">
                <span className="text-sm text-muted-foreground font-bold">Tilt Coordination Low-Pass</span>
                <BlockMath math={lpString} />
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Sinacori Flat Bode Criterion</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col items-center justify-center py-8">
            <div className={`text-5xl font-black mb-4 ${sinacoriCriterion.color} uppercase`}>
              {sinacoriCriterion.fidelity} FIDELITY
            </div>
            <div className="text-lg space-y-2 text-center">
              <p>Evaluated over <InlineMath math="\omega \in [0.5, 1.5] \text{ rad/s}" /></p>
              <p>Min Magnitude ($S_{min}$): <strong className="text-primary">{sinacoriCriterion.sMin.toFixed(3)}</strong></p>
              <p>Max Phase Lag ($\Phi_{max}$): <strong className="text-primary">{sinacoriCriterion.phiMax.toFixed(1)}°</strong></p>
            </div>
            <p className="text-sm text-muted-foreground mt-4 italic text-center max-w-sm">
              High: <InlineMath math="S_{min} \ge 0.8 \text{ and } \Phi_{max} \le 15^\circ" /> <br/>
              Medium: <InlineMath math="S_{min} \ge 0.5 \text{ and } \Phi_{max} \le 30^\circ" /> <br/>
              Low: <InlineMath math="S_{min} < 0.5 \text{ or } \Phi_{max} > 30^\circ" />
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Step Response</CardTitle>
        </CardHeader>
        <CardContent className="h-[400px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={stepData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="time" label={{ value: 'Time (s)', position: 'insideBottomRight', offset: 0 }} />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="HP" stroke="#8884d8" name="High-Pass Response" dot={false} strokeWidth={2} />
              {lpParams && <Line type="monotone" dataKey="LP" stroke="#82ca9d" name="Low-Pass Response" dot={false} strokeWidth={2} />}
              {lpParams && <Line type="monotone" dataKey="Total" stroke="#ff7300" name="Total Sum" dot={false} strokeWidth={3} />}
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Bode Magnitude Plot (dB)</CardTitle>
          </CardHeader>
          <CardContent className="h-[300px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={bodeData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis 
                  dataKey="logOmega" 
                  type="number"
                  domain={[-1, 2]} 
                  tickFormatter={(val) => Math.pow(10, val).toFixed(1)} 
                  label={{ value: 'Frequency (rad/s)', position: 'insideBottomRight', offset: -5 }} 
                />
                <YAxis domain={[-40, 5]} />
                <Tooltip labelFormatter={(val) => `Freq: ${Math.pow(10, val as number).toFixed(2)} rad/s`} />
                <ReferenceLine x={0} stroke="red" strokeDasharray="3 3" /> {/* 1 rad/s */}
                <Line type="monotone" dataKey="hpMag" stroke="#8884d8" name="HP (dB)" dot={false} isAnimationActive={false}/>
                {lpParams && <Line type="monotone" dataKey="lpMag" stroke="#82ca9d" name="LP (dB)" dot={false} isAnimationActive={false}/>}
                {lpParams && <Line type="monotone" dataKey="totalMag" stroke="#ff7300" name="Total (dB)" dot={false} strokeWidth={2} isAnimationActive={false}/>}
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Bode Phase Plot (Degrees)</CardTitle>
          </CardHeader>
          <CardContent className="h-[300px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={bodeData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis 
                  dataKey="logOmega" 
                  type="number"
                  domain={[-1, 2]} 
                  tickFormatter={(val) => Math.pow(10, val).toFixed(1)} 
                  label={{ value: 'Frequency (rad/s)', position: 'insideBottomRight', offset: -5 }} 
                />
                <YAxis domain={[-180, 180]} ticks={[-180, -90, 0, 90, 180]} />
                <Tooltip labelFormatter={(val) => `Freq: ${Math.pow(10, val as number).toFixed(2)} rad/s`} />
                <ReferenceLine x={0} stroke="red" strokeDasharray="3 3" />
                <Line type="monotone" dataKey="hpPhase" stroke="#8884d8" name="HP (°)" dot={false} isAnimationActive={false}/>
                {lpParams && <Line type="monotone" dataKey="lpPhase" stroke="#82ca9d" name="LP (°)" dot={false} isAnimationActive={false}/>}
                {lpParams && <Line type="monotone" dataKey="totalPhase" stroke="#ff7300" name="Total (°)" dot={false} strokeWidth={2} isAnimationActive={false}/>}
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>PSO Optimization Convergence</CardTitle>
        </CardHeader>
        <CardContent className="h-[300px]">
          {store.psoHistory.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={store.psoHistory}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="iteration" label={{ value: 'Iteration', position: 'insideBottomRight', offset: -5 }} />
                <YAxis label={{ value: 'Cost', angle: -90, position: 'insideLeft' }} />
                <Tooltip />
                <Line type="stepAfter" dataKey="bestCost" stroke="#3b82f6" name="Global Best Cost" strokeWidth={3} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center h-full text-muted-foreground bg-muted/20 rounded-md">
              No PSO data available. Run PSO Suggest on the Tester Interface first.
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
