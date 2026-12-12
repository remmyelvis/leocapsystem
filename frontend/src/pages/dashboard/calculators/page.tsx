import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import CalculatorsModule from "@/components/calculators/CalculatorsModule";

// The borrower's Calculators page: the SAME module as the admin panel (components/calculators/CalculatorsModule.tsx, the admin version is the
// reference), with only what a borrower needs under it: it is an estimate, and the way to apply.
export default function BorrowerCalculatorPage() {
  return (
    <>
      <CalculatorsModule />
      <div className="mx-auto w-full max-w-[1600px] px-4 pb-6 sm:px-6">
        <p className="text-xs text-slate-500">An estimate only. The exact amount and fees are confirmed when you apply, and a personal loan's rate is set after we review your application.</p>
        <div className="mt-3 flex flex-col items-start gap-y-2 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-5 sm:gap-y-1">
          <Link to="/dashboard/apply">
            <Button className="h-[44px] rounded-lg bg-red-600 px-5 text-[14px] font-bold text-white hover:bg-red-700">
              Start my application
              <ArrowRight className="ml-2 h-4 w-4" aria-hidden />
            </Button>
          </Link>
          <Link to="/faq#cost" className="tap-link inline-block py-1 text-[13px] font-semibold text-brand-blue underline underline-offset-2 hover:no-underline">
            What will it cost me?
          </Link>
        </div>
      </div>
    </>
  );
}
