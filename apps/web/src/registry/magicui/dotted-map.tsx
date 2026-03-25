import DottedMapLib from "dotted-map";

export interface Marker {
  lat: number;
  lng: number;
  label?: string;
  countryCode?: string;
  color?: string;
}

interface DottedMapProps {
  markers?: Marker[];
  lineColor?: string;
  dotColor?: string;
  backgroundColor?: string;
  className?: string;
}

export function DottedMap({
  markers = [],
  lineColor = "#6366f1",
  dotColor = "#3b4255",
  backgroundColor = "transparent",
  className,
}: DottedMapProps) {
  const map = new DottedMapLib({ height: 60, grid: "diagonal" });

  markers.forEach((marker) => {
    map.addPin({
      lat: marker.lat,
      lng: marker.lng,
      svgOptions: { color: marker.color ?? lineColor, radius: 0.5 },
    });
  });

  const svgMap = map.getSVG({
    radius: 0.22,
    color: dotColor,
    shape: "circle",
    backgroundColor,
  });

  return (
    <div className={className}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`data:image/svg+xml;utf8,${encodeURIComponent(svgMap)}`}
        alt="World map"
        className="w-full h-auto"
      />
      {markers.length > 0 && (
        <div className="flex flex-wrap justify-center gap-4 mt-4">
          {markers.map((marker) => (
            <div
              key={marker.countryCode ?? `${marker.lat},${marker.lng},${marker.label ?? ""}`}
              className="flex items-center gap-2 text-sm"
            >
              <span
                className="inline-block w-3 h-3 rounded-full"
                style={{ backgroundColor: marker.color ?? lineColor }}
              />
              <span className="text-gray-600 dark:text-gray-300">
                {marker.label ?? marker.countryCode}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
