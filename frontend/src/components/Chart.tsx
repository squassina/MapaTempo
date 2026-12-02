import { BarChart, GraphChart, LineChart } from "echarts/charts";
import { AriaComponent, AxisPointerComponent, GridComponent, LegendComponent, TitleComponent, TooltipComponent } from "echarts/components";
import { type ECharts, type EChartsCoreOption, init, use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

use([BarChart, LineChart, GraphChart, GridComponent, TooltipComponent, LegendComponent, TitleComponent, AxisPointerComponent, AriaComponent, CanvasRenderer]);

interface Props {
  option: EChartsCoreOption;
  height: number;
  label: string;
  onClick?: (params: { seriesName?: string; dataIndex: number; data: unknown; dataType?: string }) => void;
}

export const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888888";

export function Chart({ option, height, label, onClick }: Props) {
  const element = useRef<HTMLDivElement>(null);
  const chart = useRef<ECharts | null>(null);
  const click = useRef(onClick);
  click.current = onClick;
  useEffect(() => {
    const instance = init(element.current!);
    chart.current = instance;
    instance.on("click", (params) => click.current?.(params as never));
    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(element.current!);
    return () => {
      observer.disconnect();
      instance.dispose();
    };
  }, []);
  useEffect(() => chart.current?.setOption(option, { notMerge: true }), [option]);
  return <div ref={element} style={{ height }} role="img" aria-label={label} />;
}
