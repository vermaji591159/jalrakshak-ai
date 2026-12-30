import React from 'react';
import {
  ResponsiveContainer,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ComposedChart,
  Bar,
  Line,
} from 'recharts';
import { useApp } from '../../context/AppContext';

export interface RainfallDataPoint {
  date: string;
  rainfall: number | null;
  historicalAvg: number;
}

interface RainfallChartProps {
  data: RainfallDataPoint[];
  barColor?: string;
  lineColor?: string;
  height?: number;
  yAxisLabel?: string;
}

export const RainfallChart: React.FC<RainfallChartProps> = ({
  data,
  barColor = '#0284c7',
  lineColor = '#2563eb',
  height = 220,
  yAxisLabel = 'Rainfall (mm)',
}) => {
  const { resolvedTheme } = useApp();
  const isDark = resolvedTheme === 'dark';
  const gridStroke = isDark ? 'rgba(148, 184, 218, 0.14)' : 'rgba(0, 0, 0, 0.06)';
  const axisStroke = isDark ? 'rgba(148, 184, 218, 0.25)' : '#94a3b8';
  const tickColor = isDark ? '#A9B9CB' : '#64748b';
  const tooltipBg = isDark ? '#0B1B2D' : '#ffffff';
  const tooltipBorder = isDark ? 'rgba(38, 198, 218, 0.35)' : '#e2e8f0';
  const tooltipText = isDark ? '#F4F7FB' : '#0f172a';

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="barGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={barColor} stopOpacity={0.9} />
              <stop offset="100%" stopColor={barColor} stopOpacity={0.4} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
          <XAxis
            dataKey="date"
            stroke={axisStroke}
            tick={{ fill: tickColor, fontSize: 11 }}
            tickLine={false}
          />
          <YAxis
            stroke={axisStroke}
            tick={{ fill: tickColor, fontSize: 11 }}
            tickLine={false}
            label={{ value: yAxisLabel, angle: -90, position: 'insideLeft', fill: tickColor, fontSize: 10, offset: 10 }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: tooltipBg,
              borderColor: tooltipBorder,
              borderRadius: '12px',
              boxShadow: isDark ? '0 14px 32px -8px rgba(2, 8, 18, 0.75)' : '0 10px 25px -5px rgba(0, 0, 0, 0.1)',
              color: tooltipText,
              fontSize: '12px',
              fontWeight: 500,
            }}
            labelStyle={{ color: tooltipText, fontWeight: 700, marginBottom: '4px' }}
            formatter={(value: any, name: any) => {
              if (name === 'rainfall' || name === 'Daily Rainfall') {
                if (value === null || value === undefined) return ['No Data (Missing)', 'Observed Rainfall'];
                if (value === 0) return ['0.0 mm (Measured Zero Rain)', 'Observed Rainfall'];
                return [`${value} mm`, 'Observed Rainfall'];
              }
              return [`${value} mm`, 'Historical Baseline'];
            }}
          />
          <Legend
            verticalAlign="top"
            align="right"
            wrapperStyle={{ paddingBottom: '10px', fontSize: '11px', color: tickColor, fontWeight: 500 }}
          />
          <Bar
            dataKey="rainfall"
            name="Daily Rainfall"
            fill="url(#barGradient)"
            radius={[4, 4, 0, 0]}
            maxBarSize={28}
          />
          <Line
            type="monotone"
            dataKey="historicalAvg"
            name="Historical Average"
            stroke={lineColor}
            strokeDasharray="4 4"
            strokeWidth={2}
            dot={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
};
