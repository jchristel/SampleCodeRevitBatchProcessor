using Newtonsoft.Json.Serialization;

namespace duHastNet.DocManager.Core.Services;

/// <summary>
/// Limits the types a settings file may name in "$type" to those settings are made of.
/// The settings folder can be shared, and creating an arbitrary type named in a file
/// could run code on the machine reading it.
/// </summary>
internal sealed class SettingsTypeBinder : DefaultSerializationBinder
{
    public override Type BindToType(string? assemblyName, string typeName)
    {
        var type = base.BindToType(assemblyName, typeName);
        return IsAllowed(type)
            ? type
            : throw new Newtonsoft.Json.JsonSerializationException($"Type '{typeName}' is not allowed in a settings file.");
    }

    private static bool IsAllowed(Type type)
    {
        if (type.IsArray)
        {
            return IsAllowed(type.GetElementType()!);
        }

        if (type.IsGenericType)
        {
            var space = type.Namespace ?? string.Empty;
            return (space.StartsWith("System.Collections", StringComparison.Ordinal) || type.Assembly == typeof(SettingsTypeBinder).Assembly)
                && type.GetGenericArguments().All(IsAllowed);
        }

        return type.Assembly == typeof(SettingsTypeBinder).Assembly
            || type.IsPrimitive
            || type == typeof(string)
            || type == typeof(decimal)
            || type == typeof(DateTime)
            || type == typeof(DateOnly)
            || type == typeof(Guid)
            || type == typeof(object);
    }
}
