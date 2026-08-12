import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

export default async function changeUsername({newUsername, userId}){
    const res = await authFetch(`${API_BASE_URL}/api/users/${userId}/`,{
        method: "PATCH",
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json',

        },
        body: JSON.stringify({ username: newUsername })
    })
    if(!res.ok){
        // #152: surface a structured message via getErrorMessage instead
        // of throwing the JSON-stringified body. Callers that need the
        // raw per-field shape can still read err.fields.
        const error = await res.json().catch(() => ({}));
        const err = createApiError(res, error, "auth.changeUsernameFailed");
        err.code = error?.code || null;
        err.fields = error;
        err.status = res.status;
        throw err;
    }
    const data = await res.json();
    return data;
}