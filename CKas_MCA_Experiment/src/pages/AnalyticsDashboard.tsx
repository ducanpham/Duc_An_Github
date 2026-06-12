import { useStore, type EvaluationRecord } from "@/store/useStore"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceArea, Cell, ZAxis } from 'recharts'

export default function AnalyticsDashboard() {
  const store = useStore()

  const handleExportCSV = () => {
    if (store.logs.length === 0) return;
    
    // Flatten config to CSV
    const headers = ['id', 'timestamp', 'syncScore', 'falseCueScore', 'miscScore', 'betterVariant', 'tunedPaths'];
    const rows = store.logs.map(log => [
      log.id,
      log.timestamp,
      log.syncScore,
      log.falseCueScore,
      log.miscScore,
      log.betterVariant,
      log.tunedPaths.join(';')
    ].join(','));
    
    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(','), ...rows].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    link.setAttribute("download", `mca_evaluation_${timestamp}.csv`);
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  const handleExportJSON = () => {
    if (store.logs.length === 0) return;
    const jsonString = JSON.stringify(store.logs, null, 2);
    const blob = new Blob([jsonString], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    link.download = `mca_evaluation_${timestamp}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  // Pre-process data for Scatter Plot (Example: mapping MISC score vs Sync score)
  const chartData = store.logs.map(log => ({
    x: log.falseCueScore,
    y: log.syncScore,
    z: log.miscScore,
    id: log.id.slice(0, 4)
  }));

  const getColorByFidelity = (sync: number, falseCue: number, misc: number) => {
    if (sync >= 6 && falseCue >= 6 && misc <= 1) return '#22c55e'; // High fidelity (Green)
    if (sync >= 4 && falseCue >= 4 && misc <= 3) return '#eab308'; // Medium fidelity (Yellow)
    return '#ef4444'; // Low fidelity (Red)
  }

  return (
    <div className="max-w-6xl mx-auto pb-12">
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Analytics Dashboard</h1>
          <p className="text-muted-foreground">Visualize and export evaluation data.</p>
        </div>
        <div className="flex gap-4">
          <Button variant="outline" onClick={handleExportCSV} disabled={store.logs.length === 0}>Export CSV</Button>
          <Button onClick={handleExportJSON} disabled={store.logs.length === 0}>Export JSON</Button>
          <Button variant="destructive" onClick={() => {
            if(confirm("Are you sure you want to clear all logs?")) store.clearLogs();
          }}>Clear Data</Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-8 mb-8">
        <Card>
          <CardHeader>
            <CardTitle>Perceptual Equivalence Map (Scatter Plot)</CardTitle>
          </CardHeader>
          <CardContent className="h-[500px]">
            {store.logs.length === 0 ? (
              <div className="flex items-center justify-center h-full text-muted-foreground border-2 border-dashed rounded-lg">
                No data available. Run some tests first.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 20, right: 20, bottom: 40, left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" dataKey="x" name="False Cues Score" domain={[1, 7]} label={{ value: "False Cues (Higher = Better)", position: 'bottom', offset: 0 }} />
                  <YAxis type="number" dataKey="y" name="Sync Score" domain={[1, 7]} label={{ value: "Synchronization Score", angle: -90, position: 'left' }} />
                  <ZAxis type="number" dataKey="z" range={[100, 500]} name="MISC Score" />
                  
                  {/* Reference Areas for Fidelity Regions */}
                  <ReferenceArea x1={6} x2={7} y1={6} y2={7} fill="#22c55e" fillOpacity={0.1} />
                  <ReferenceArea x1={4} x2={6} y1={4} y2={6} fill="#eab308" fillOpacity={0.1} />
                  <ReferenceArea x1={1} x2={4} y1={1} y2={4} fill="#ef4444" fillOpacity={0.05} />

                  <Tooltip cursor={{ strokeDasharray: '3 3' }} 
                    content={({ active, payload }) => {
                      if (active && payload && payload.length) {
                        const data = payload[0].payload;
                        return (
                          <div className="bg-background border p-3 rounded shadow-lg text-sm">
                            <p><strong>Sync Score:</strong> {data.y}</p>
                            <p><strong>False Cues:</strong> {data.x}</p>
                            <p><strong>MISC (Sickness):</strong> {data.z}</p>
                            <p><strong>Test ID:</strong> {data.id}</p>
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Scatter name="Evaluations" data={chartData}>
                    {chartData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={getColorByFidelity(entry.y, entry.x, entry.z)} />
                    ))}
                  </Scatter>
                </ScatterChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Evaluation Logs ({store.logs.length})</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="relative w-full overflow-auto">
            <table className="w-full caption-bottom text-sm">
              <thead className="[&_tr]:border-b">
                <tr className="border-b transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted">
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Time</th>
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Better Variant</th>
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Sync</th>
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">False Cues</th>
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">MISC</th>
                  <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Tuned Params</th>
                </tr>
              </thead>
              <tbody className="[&_tr:last-child]:border-0">
                {store.logs.map((log) => (
                  <tr key={log.id} className="border-b transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted">
                    <td className="p-4 align-middle">{new Date(log.timestamp).toLocaleTimeString()}</td>
                    <td className="p-4 align-middle font-bold">{log.betterVariant}</td>
                    <td className="p-4 align-middle">{log.syncScore}</td>
                    <td className="p-4 align-middle">{log.falseCueScore}</td>
                    <td className="p-4 align-middle">{log.miscScore}</td>
                    <td className="p-4 align-middle text-xs truncate max-w-[200px]" title={log.tunedPaths.join(', ')}>
                      {log.tunedPaths.length > 0 ? log.tunedPaths.join(', ') : 'None'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
