import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./Button";

const meta = { component: Button, args: { children: "Claim" } } satisfies Meta<typeof Button>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Plain: Story = {};
export const Primary: Story = { args: { primary: true } };
export const Busy: Story = { args: { primary: true, busy: true } };
export const Disabled: Story = { args: { disabled: true } };
