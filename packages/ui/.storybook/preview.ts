import type { Preview } from "@storybook/react";
import "../../../apps/ops-console/src/index.css";

const preview: Preview = {
  parameters: {
    backgrounds: { default: "console" },
    controls: { expanded: true },
  },
  decorators: [
    (Story) => {
      document.documentElement.style.background = "#0f1419";
      return Story();
    },
  ],
};

export default preview;
