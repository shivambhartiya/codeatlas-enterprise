import LoadingOrb from '../shared/LoadingOrb';

export default function ScanAnimation({ steps, currentStep }) {
  return <LoadingOrb steps={steps} currentStep={currentStep} title="Building Engineering Intelligence" />;
}
