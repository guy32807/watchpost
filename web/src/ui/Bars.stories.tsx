import type { Meta, StoryObj } from "@storybook/react-vite";
import { Bars } from "./Bars";
import { Stat } from "./Stat";

const minute = (n: number) => `9:${String(n).padStart(2, "0")}`;
const meta = {
  component: Bars,
  args: {
    title: "Events in the last hour",
    unit: "events",
    bars: Array.from({ length: 60 }, (_, i) => ({ label: minute(i), value: Math.round(90 + 40 * Math.sin(i / 6)) })),
  },
} satisfies Meta<typeof Bars>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Steady: Story = {};
export const Empty: Story = {
  args: { bars: Array.from({ length: 60 }, (_, i) => ({ label: minute(i), value: 0 })) },
};
export const OneNumber: Story = { render: () => <Stat label="Waiting" value="1,204" note="messages" /> };
