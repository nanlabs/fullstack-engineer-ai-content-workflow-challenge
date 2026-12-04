import { useProviders } from "../api/queries";
import { Select } from "./ui";

/** Only shown when there is something to choose. Empty means the default. */
export function ProviderSelect({
	value,
	onChange,
}: {
	value: string;
	onChange: (provider: string) => void;
}) {
	const providers = useProviders();
	if ((providers.data?.providers.length ?? 0) < 2) return null;
	return (
		<Select
			label="Provider"
			value={value}
			onChange={(event) => onChange(event.target.value)}
		>
			<option value="">Default ({providers.data?.default})</option>
			{providers.data?.providers.map((option) => (
				<option key={option.name} value={option.name}>
					{option.name} · {option.model}
				</option>
			))}
		</Select>
	);
}
