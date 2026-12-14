import { describe, expect, it, vi } from "vitest";

vi.mock("arches", () => ({
    default: {
        translations: {
            bufferUnitMeters: "metros",
            bufferUnitFeet: "pies",
            drawAMarker: "marcador",
            drawAPolyline: "línea",
            drawAPolygon: "polígono",
        },
    },
}));

import MapFilterViewModel from "./map-filter";

describe("map filter translations", () => {
    it("uses translated labels while retaining the filter values", () => {
        const filter = new MapFilterViewModel({});

        expect(filter.bufferUnits).toEqual([
            { name: "metros", val: "m" },
            { name: "pies", val: "ft" },
        ]);
        expect(filter.spatialFilterTypes.map(({ title }) => title)).toEqual([
            "marcador",
            "línea",
            "polígono",
        ]);
        expect(filter.drawModes).toEqual([
            "draw_point",
            "draw_line_string",
            "draw_polygon",
        ]);
    });
});
