import API_BASE_URL from "./api";
import { authFetch } from "./authClient";
import { createApiError } from "./apiErrors";

export default async function changePassword({oldPassword, newPassword, confirmPassword}){
    const res = await authFetch(`${API_BASE_URL}/api/users/me/change-password/`,{
        method: "POST",
        credentials: 'include',
        headers:{
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            "old_password" : oldPassword,
            "new_password": newPassword,
            "confirm_password": confirmPassword
        })
    });
    if(!res.ok){
        // #152: structured message via getErrorMessage. Surfaces the BE's
        // per-field complaint ("Погрешна лозинка." from `old_password`)
        // instead of the JSON-stringified blob the dialog used to ignore.
        const error = await res.json().catch(() => ({}));
        const err = createApiError(res, error, "auth.changePasswordFailed");
        err.code = error?.code || null;
        err.fields = error;
        err.status = res.status;
        throw err;
    }
    const data = await res.json();
    return data;
}