import { TourWalkthroughClient } from "./TourWalkthroughClient";

// Next.js 15 App Router requirement: params is an asynchronous Promise
export default async function TourPage({
  params,
}: {
  params: Promise<{ unitId: string }>;
}) {
  const { unitId } = await params;
  return <TourWalkthroughClient unitId={unitId} />;
}

