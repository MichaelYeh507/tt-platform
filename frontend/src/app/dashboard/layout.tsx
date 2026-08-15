import { DashboardNav } from "@/components/DashboardNav";

export default function DashboardLayout({
  children,
}: LayoutProps<"/dashboard">) {
  return (
    <div className="flex min-h-full flex-col">
      <DashboardNav />
      <main className="flex-1">{children}</main>
    </div>
  );
}
