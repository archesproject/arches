import { describe, expect, it, vi } from "vitest";

vi.mock("arches", () => ({
    default: {
        translations: {
            carousel: "carrusel",
            slide: "diapositiva",
            previousImage: "anterior",
            nextImage: "siguiente",
            carouselPosition: (current, total) => `${total}: ${current}`,
            showImage: (number) => `mostrar ${number}`,
        },
    },
}));

import ko from "knockout";
import carousel from "./carousel";

describe("carousel translations", () => {
    it("localizes controls and positions without changing navigation", () => {
        const element = document.createElement("div");
        const items = ko.observableArray([{ src: "first" }, { src: "second" }]);
        carousel.init(element, () => ({ content: { data: items } }));

        expect(element.getAttribute("aria-roledescription")).toBe("carrusel");
        const slides = element.querySelectorAll(".arches-carousel-slide");
        expect(slides[0].getAttribute("aria-label")).toBe("2: 1");
        expect(slides[0].getAttribute("aria-roledescription")).toBe(
            "diapositiva",
        );
        expect(
            element
                .querySelector(".arches-carousel-indicator")
                .getAttribute("aria-label"),
        ).toBe("mostrar 1");
        const next = element.querySelector(".arches-carousel-control--next");
        expect(next.getAttribute("aria-label")).toBe("siguiente");
        next.click();
        expect(slides[1].getAttribute("aria-hidden")).toBe("false");
        ko.cleanNode(element);
    });
});
